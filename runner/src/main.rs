//! template-runner: applies an extraction template to pages with no model calls.
//!   files  <html files...>         parse local files (benchmarks, parity tests)
//!   urls   --urls-file list.txt     fetch a list of URLs concurrently
//!   crawl  --start URL              follow the template's next-page link
//! Records go to --out as JSON lines; a stats object (pages, items, fill rates, timing) goes to stdout.
mod extract;
mod template;

use std::{fs, io::Write, path::PathBuf, sync::Arc, time::Instant};

use anyhow::{Context, Result, bail};
use clap::{Parser, Subcommand};
use futures::{StreamExt, stream};
use serde_json::json;

use extract::{Compiled, fill_rates};
use template::{Record, Template};

#[derive(Parser)]
#[command(version, about)]
struct Cli {
    #[arg(long)]
    template: PathBuf,
    #[arg(long, default_value = "-")]
    out: String,
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    Files {
        paths: Vec<PathBuf>,
    },
    Urls {
        #[arg(long)]
        urls_file: PathBuf,
        #[arg(long, default_value_t = 32)]
        concurrency: usize,
    },
    Crawl {
        #[arg(long)]
        start: String,
        #[arg(long, default_value_t = 1000)]
        max_pages: usize,
    },
}

struct Page {
    source: String,
    records: Vec<Record>,
    error: Option<String>,
}

fn client() -> Result<reqwest::Client> {
    Ok(reqwest::Client::builder()
        .user_agent("template-runner/0.1")
        .timeout(std::time::Duration::from_secs(20))
        .pool_max_idle_per_host(64)
        .build()?)
}

async fn fetch(c: &reqwest::Client, url: &str) -> Result<String> {
    // Two retries with backoff for transient errors; 4xx is final.
    let mut wait = 200;
    for attempt in 0..3 {
        match c.get(url).send().await {
            Ok(r) if r.status().is_success() => return Ok(r.text().await?),
            Ok(r) if r.status().is_client_error() => bail!("{url}: HTTP {}", r.status()),
            Ok(r) if attempt == 2 => bail!("{url}: HTTP {}", r.status()),
            Err(e) if attempt == 2 => return Err(e.into()),
            _ => {}
        }
        tokio::time::sleep(std::time::Duration::from_millis(wait)).await;
        wait *= 3;
    }
    unreachable!()
}

#[tokio::main]
async fn main() -> Result<()> {
    let cli = Cli::parse();
    let template: Template =
        serde_json::from_str(&fs::read_to_string(&cli.template).context("read template")?)
            .context("parse template")?;
    if template.render == "browser" {
        bail!("this template needs a browser (render=browser); use the Python runner");
    }
    let compiled = Arc::new(Compiled::new(template)?);
    let started = Instant::now();
    let pages: Vec<Page> = match cli.cmd {
        Cmd::Files { paths } => paths
            .iter()
            .map(|p| match fs::read_to_string(p) {
                Ok(html) => Page {
                    source: p.display().to_string(),
                    records: compiled.extract(&html),
                    error: None,
                },
                Err(e) => Page {
                    source: p.display().to_string(),
                    records: vec![],
                    error: Some(e.to_string()),
                },
            })
            .collect(),
        Cmd::Urls {
            urls_file,
            concurrency,
        } => {
            let c = client()?;
            let urls: Vec<String> = fs::read_to_string(urls_file)?
                .lines()
                .map(str::trim)
                .filter(|l| !l.is_empty())
                .map(String::from)
                .collect();
            stream::iter(urls)
                .map(|u| {
                    let (c, compiled) = (c.clone(), compiled.clone());
                    async move {
                        match fetch(&c, &u).await {
                            Ok(html) => Page {
                                records: compiled.extract(&html),
                                source: u,
                                error: None,
                            },
                            Err(e) => Page {
                                source: u,
                                records: vec![],
                                error: Some(e.to_string()),
                            },
                        }
                    }
                })
                .buffer_unordered(concurrency)
                .collect()
                .await
        }
        Cmd::Crawl { start, max_pages } => {
            let c = client()?;
            let mut out = Vec::new();
            let mut url = Some(start);
            while let Some(u) = url.take() {
                if out.len() >= max_pages {
                    break;
                }
                match fetch(&c, &u).await {
                    Ok(html) => {
                        url = compiled.next_page(&html).map(|href| {
                            reqwest::Url::parse(&u)
                                .and_then(|b| b.join(&href))
                                .map(|x| x.to_string())
                                .unwrap_or(href)
                        });
                        out.push(Page {
                            records: compiled.extract(&html),
                            source: u,
                            error: None,
                        });
                    }
                    Err(e) => out.push(Page {
                        source: u,
                        records: vec![],
                        error: Some(e.to_string()),
                    }),
                }
            }
            out
        }
    };
    let seconds = started.elapsed().as_secs_f64();

    let mut sink: Box<dyn Write> = if cli.out == "-" {
        Box::new(std::io::sink())
    } else {
        Box::new(std::io::BufWriter::new(fs::File::create(&cli.out)?))
    };
    let mut all: Vec<Record> = Vec::new();
    for p in &pages {
        for r in &p.records {
            let mut row = r.clone();
            row.insert("_source".into(), json!(p.source));
            writeln!(sink, "{}", serde_json::to_string(&row)?)?;
        }
        all.extend(p.records.iter().cloned());
    }
    sink.flush()?;
    let errors: Vec<_> = pages
        .iter()
        .filter_map(|p| {
            p.error
                .as_ref()
                .map(|e| json!({"source": p.source, "error": e}))
        })
        .collect();
    let empty_pages = pages
        .iter()
        .filter(|p| p.error.is_none() && p.records.is_empty())
        .count();
    println!(
        "{}",
        json!({
            "pages": pages.len(),
            "items": all.len(),
            "empty_pages": empty_pages,
            "errors": errors,
            "fill": fill_rates(&all, &compiled.template.fields),
            "seconds": (seconds * 1000.0).round() / 1000.0,
            "pages_per_second": if seconds > 0.0 { (pages.len() as f64 / seconds).round() } else { 0.0 },
        })
    );
    Ok(())
}
