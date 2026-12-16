import { ArrowLeft, Play } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Fill, StatusBadge } from "@/components/StatusBadge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type FieldRule, type SiteDetail, type TemplateRow } from "@/lib/api";

const when = (s: string) => new Date(s).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

function rule(r: FieldRule) {
  const parts = [r.selector === "" ? "(item)" : r.selector, r.attr && r.attr !== "text" ? `@${r.attr}` : "", r.regex ? `/${r.regex}/` : "", r.multiply ? `x${r.multiply}` : "", r.map ? "map" : "", r.date_format ?? ""];
  return parts.filter(Boolean).join("  ");
}

function TemplateDiff({ now, before }: { now: TemplateRow; before?: TemplateRow }) {
  const prev = new Map(before?.template.fields.map((f) => [f.name, rule(f)]));
  return (
    <div className="overflow-x-auto font-mono text-xs">
      <div className="mb-2">
        <span className="text-muted-foreground">item </span>
        {before && before.template.item_selector !== now.template.item_selector && <span className="mr-2 text-red-600 line-through">{before.template.item_selector}</span>}
        <span className={before && before.template.item_selector !== now.template.item_selector ? "text-emerald-700" : ""}>{now.template.item_selector}</span>
      </div>
      <table>
        <tbody>
          {now.template.fields.map((f) => {
            const old = prev.get(f.name);
            const changed = before && old !== rule(f);
            return (
              <tr key={f.name} className="align-top">
                <td className="pr-4 text-muted-foreground">{f.name}</td>
                <td>
                  {changed && old && <div className="text-red-600 line-through">{old}</div>}
                  <div className={changed ? "text-emerald-700" : ""}>{rule(f)}</div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function SitePage({ id, onBack }: { id: string; onBack: () => void }) {
  const [s, setS] = useState<SiteDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.site(id).then(setS), [id]);
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);
  if (!s) return null;
  const run = async (runner: "rust" | "python") => {
    setBusy(true);
    try {
      const r = await api.run(id, runner);
      toast[r.drift.length ? "warning" : "success"](r.drift.length ? `Drift: ${r.drift[0]}` : `${r.items} items from ${r.pages} pages in ${r.seconds}s`);
      load();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const fieldNames = s.templates[0]?.template.fields.map((f) => f.name) ?? [];
  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="sm" onClick={onBack}><ArrowLeft className="size-4" /> Sites</Button>
          <div>
            <h1 className="text-lg font-semibold">{s.id}</h1>
            <p className="text-xs text-muted-foreground">{s.kind} schema · {s.start_url} · fetch: {s.render}</p>
          </div>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" disabled={busy} onClick={() => run("python")}>Run (Python)</Button>
          <Button size="sm" disabled={busy || s.render === "browser"} onClick={() => run("rust")}><Play className="size-4" /> Run (Rust)</Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {s.templates.slice(0, 2).map((t, i) => (
          <Card key={t.version} size="sm">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-sm">
                Template v{t.version} <StatusBadge status={t.status} /> <span className="font-normal text-muted-foreground">{t.source}</span>
              </CardTitle>
              <CardDescription>
                {t.model} · {t.attempts} attempt{t.attempts === 1 ? "" : "s"} · {t.input_tokens.toLocaleString("en-US")} in / {t.output_tokens.toLocaleString("en-US")} out tokens · {when(t.created_at)}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <TemplateDiff now={t} before={i === 0 ? s.templates[1] : undefined} />
              {t.validation.problems.length > 0 && <p className="mt-3 text-xs text-red-700">{t.validation.problems.join("; ")}</p>}
            </CardContent>
          </Card>
        ))}
      </div>

      <div>
        <h2 className="mb-2 text-sm font-medium">Runs</h2>
        <div className="rounded-lg border bg-background">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Run</TableHead>
                <TableHead>Template</TableHead>
                <TableHead>Runner</TableHead>
                <TableHead className="text-right">Pages</TableHead>
                <TableHead className="text-right">Items</TableHead>
                <TableHead className="text-right">Seconds</TableHead>
                {fieldNames.map((f) => <TableHead key={f}>{f}</TableHead>)}
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {s.runs.map((r) => (
                <TableRow key={r.id}>
                  <TableCell className="text-muted-foreground">{when(r.created_at)}</TableCell>
                  <TableCell>v{r.template_version}</TableCell>
                  <TableCell>{r.runner}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.pages}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.items}</TableCell>
                  <TableCell className="text-right tabular-nums">{Number(r.seconds).toFixed(2)}</TableCell>
                  {fieldNames.map((f) => <TableCell key={f}><Fill value={r.fill[f] ?? 0} /></TableCell>)}
                  <TableCell>{r.drift ? <StatusBadge status="drift" /> : <StatusBadge status="ok" />}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>

      {s.drift_events.length > 0 && (
        <div>
          <h2 className="mb-2 text-sm font-medium">Layout changes</h2>
          <div className="rounded-lg border bg-background">
            <Table>
              <TableHeader>
                <TableRow><TableHead>Found</TableHead><TableHead>Template</TableHead><TableHead>Problems</TableHead><TableHead>Status</TableHead></TableRow>
              </TableHeader>
              <TableBody>
                {s.drift_events.map((d) => (
                  <TableRow key={d.id}>
                    <TableCell className="text-muted-foreground">{when(d.created_at)}</TableCell>
                    <TableCell>v{d.template_version}{d.repaired_version ? ` to v${d.repaired_version}` : ""}</TableCell>
                    <TableCell className="max-w-xl whitespace-normal text-xs">{d.problems.join("; ")}</TableCell>
                    <TableCell><StatusBadge status={d.status} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}
    </div>
  );
}
