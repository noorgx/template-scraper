"""Writes docs/diagrams/architecture.drawio (9 pages). Run: python scripts/generate_diagrams.py
Export: draw.io -x -f png -p <page, from 1> -o docs/diagrams/<n>.png docs/diagrams/architecture.drawio
"""

import pathlib
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "diagrams" / "architecture.drawio"

# One color meaning on every page
OURS = "#1971C2"  # built in this repo
EXT = "#E8590C"  # outside systems and people's tools
DATA = "#2B8A3E"  # data stores, queues, caches
INFRA = "#495057"  # hosting, CI, network
RED = "#C92A2A"  # failure path
GREY = "#868E96"
FILL = {OURS: "#E7F5FF", EXT: "#FFF4E6", DATA: "#EBFBEE", INFRA: "#F1F3F5", RED: "#FFF5F5"}

# AWS architecture icon colors (official categories)
AWS_COMPUTE = "#ED7100"
AWS_DB = "#C925D1"
AWS_STORAGE = "#7AA116"
AWS_NET = "#8C4FFF"
AWS_SEC = "#DD344C"
AWS_MGMT = "#E7157B"
AWS_APP = "#E7157B"


class Page:
    def __init__(self, key, name, w=1500, h=900):
        self.key, self.name, self.w, self.h = key, name, w, h
        self.cells, self.n = [], 1

    def id(self):
        self.n += 1
        return f"{self.key}{self.n}"

    def add(self, style, value="", x=0, y=0, w=120, h=60, parent="1", edge=False, src=None, tgt=None, points=None):
        cid = self.id()
        a = f'id="{cid}" value="{escape(value, {chr(34): "&quot;"})}" style="{style}" parent="{parent}"'
        if edge:
            a += ' edge="1"' + (f' source="{src}"' if src else "") + (f' target="{tgt}"' if tgt else "")
            pts = ""
            if points:
                pts = '<Array as="points">' + "".join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points) + "</Array>"
            geo = f'<mxGeometry relative="1" as="geometry">{pts}</mxGeometry>'
        else:
            a += ' vertex="1"'
            geo = f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
        self.cells.append(f"<mxCell {a}>{geo}</mxCell>")
        return cid

    def title(self, text, sub=""):
        self.add("text;html=1;fontSize=20;fontStyle=1;align=left;verticalAlign=middle;", text, 40, 16, 1000, 32)
        if sub:
            self.add("text;html=1;fontSize=12;fontColor=#495057;align=left;verticalAlign=middle;", sub, 40, 46, 1300, 22)

    def box(self, label, x, y, w, h, color, bold=False, size=12):
        return self.add(
            f"rounded=1;arcSize=8;html=1;whiteSpace=wrap;fillColor={FILL.get(color, '#FFFFFF')};strokeColor={color};"
            f"strokeWidth=1.5;fontSize={size};{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def db(self, label, x, y, w=120, h=74, color=DATA):
        return self.add(
            f"shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=10;html=1;whiteSpace=wrap;fillColor={FILL[color]};"
            f"strokeColor={color};strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def queue(self, label, x, y, w=150, h=48):
        return self.add(
            f"shape=mxgraph.basic.layered_rect;dx=8;html=1;whiteSpace=wrap;fillColor={FILL[DATA]};strokeColor={DATA};"
            "strokeWidth=1.5;fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def redis(self, label, x, y, size=54):
        # Official Redis logo shape from the draw.io "mscae" / "cisco" set is not stable; use the AWS ElastiCache icon.
        return self.aws("elasticache_for_redis", label, x, y, AWS_DB, size)

    def group(self, label, x, y, w, h, color, dashed=True):
        return self.add(
            f"rounded=1;arcSize=3;html=1;fillColor=none;{'dashed=1;' if dashed else ''}strokeColor={color};strokeWidth=2;"
            f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=4;fontStyle=1;fontColor={color};fontSize=12;",
            label,
            x,
            y,
            w,
            h,
        )

    def aws_group(self, kind, label, x, y, w, h, stroke, dashed=False):
        icons = {
            "cloud": "group_aws_cloud_alt",
            "region": "group_region",
            "vpc": "group_vpc2",
            "public": "group_security_group",
            "private": "group_security_group",
            "az": None,
        }
        icon = icons.get(kind)
        style = (
            f"points=[];outlineConnect=0;html=1;whiteSpace=wrap;fontSize=12;fontStyle=1;container=1;collapsible=0;"
            f"recursiveResize=0;shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.{icon};strokeColor={stroke};fillColor=none;"
            f"verticalAlign=top;align=left;spacingLeft=30;fontColor={stroke};{'dashed=1;' if dashed else 'dashed=0;'}"
            if icon
            else f"rounded=0;html=1;fillColor=none;dashed=1;strokeColor={stroke};verticalAlign=top;align=center;fontColor={stroke};fontSize=12;fontStyle=1;"
        )
        return self.add(style, label, x, y, w, h)

    def aws(self, res, label, x, y, color, size=54):
        return self.add(
            f"sketch=0;outlineConnect=0;fontColor=#232F3E;gradientColor=none;fillColor={color};strokeColor=#ffffff;dashed=0;"
            f"verticalLabelPosition=bottom;verticalAlign=top;align=center;html=1;fontSize=11;fontStyle=0;aspect=fixed;"
            f"shape=mxgraph.aws4.resourceIcon;resIcon=mxgraph.aws4.{res};labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def person(self, label, x, y):
        return self.add(
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;fontSize=12;"
            "strokeColor=#343A40;fillColor=#FFFFFF;",
            label,
            x,
            y,
            30,
            56,
        )

    def arrow(self, s, t, label="", color=GREY, dashed=False, points=None, both=False):
        return self.add(
            f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={color};strokeWidth=1.5;"
            f"fontSize=10;labelBackgroundColor=#FFFFFF;{'dashed=1;' if dashed else ''}{'startArrow=block;startFill=1;' if both else ''}",
            label,
            edge=True,
            src=s,
            tgt=t,
            points=points,
        )

    def line(self, s, t, label=""):
        return self.add(
            f"endArrow=none;html=1;strokeColor={GREY};fontSize=10;labelBackgroundColor=#FFFFFF;", label, edge=True, src=s, tgt=t
        )

    def text(self, label, x, y, w=300, h=24, size=11, bold=False, color="#212529", align="left"):
        return self.add(
            f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;fontSize={size};fontColor={color};"
            f"{'fontStyle=1;' if bold else ''}",
            label,
            x,
            y,
            w,
            h,
        )

    def legend(self, x, y):
        self.text("Legend", x, y, 120, 20, 12, True)
        for i, (c, t) in enumerate(
            [
                (OURS, "Built in this repo"),
                (EXT, "Outside system / user tool"),
                (DATA, "Data store / queue / cache"),
                (INFRA, "Hosting / CI / network"),
                (RED, "Failure path"),
            ]
        ):
            self.add(f"rounded=1;html=1;fillColor={FILL[c]};strokeColor={c};strokeWidth=1.5;", "", x, y + 26 + i * 22, 16, 14)
            self.text(t, x + 24, y + 21 + i * 22, 190, 22, 11)

    def table(self, title, fields, x, y, color=DATA, w=240):
        h = 26 + 16 * len(fields)
        cid = self.add(
            f"swimlane;fontStyle=1;startSize=26;fillColor={FILL.get(color, '#fff')};strokeColor={color};html=1;fontSize=12;",
            title,
            x,
            y,
            w,
            h,
        )
        self.add(
            "text;html=1;align=left;verticalAlign=top;spacingLeft=6;fontSize=10;whiteSpace=wrap;",
            "<br>".join(fields),
            0,
            26,
            w,
            h - 26,
            parent=cid,
        )
        return cid

    def az(self, path, label, x, y, size=50):
        return self.add(
            f"image;aspect=fixed;html=1;points=[];align=center;fontSize=11;image=img/lib/azure2/{path}.svg;"
            "verticalLabelPosition=bottom;verticalAlign=top;labelBackgroundColor=#FFFFFF;",
            label,
            x,
            y,
            size,
            size,
        )

    def phone(self, label, x, y, color=OURS):
        return self.add(
            f"shape=mxgraph.android.phone2;strokeWidth=2;html=1;fillColor={FILL[color]};strokeColor={color};"
            "verticalLabelPosition=bottom;verticalAlign=top;fontSize=11;whiteSpace=wrap;",
            label,
            x,
            y,
            50,
            90,
        )

    def state(self, label, x, y, color=OURS, w=150, h=50):
        return self.add(
            f"rounded=1;arcSize=30;html=1;whiteSpace=wrap;fillColor={FILL[color]};strokeColor={color};fontSize=11;",
            label,
            x,
            y,
            w,
            h,
        )

    def dot(self, x, y):
        return self.add("ellipse;html=1;fillColor=#212529;strokeColor=none;", "", x, y, 20, 20)

    def xml(self):
        edges = [c for c in self.cells if 'edge="1"' in c]
        others = [c for c in self.cells if 'edge="1"' not in c]
        body = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(edges + others)
        return (
            f'<diagram id="{self.key}" name="{escape(self.name)}"><mxGraphModel dx="{self.w}" dy="{self.h}" grid="1" gridSize="10" '
            f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" '
            f'pageHeight="{self.h}" math="0" shadow="0"><root>{body}</root></mxGraphModel></diagram>'
        )


pages = []


def msg(p, xs, a, b, label, y, color="#212529"):
    p.add(
        f"endArrow=block;endFill=1;html=1;strokeColor={color};fontSize=10;labelBackgroundColor=none;verticalAlign=bottom;fontColor={color};",
        label,
        edge=True,
    )
    p.cells[-1] = p.cells[-1].replace(
        '<mxGeometry relative="1" as="geometry"></mxGeometry>',
        f'<mxGeometry relative="1" as="geometry"><mxPoint x="{xs[a]}" y="{y}" as="sourcePoint"/><mxPoint x="{xs[b]}" y="{y}" as="targetPoint"/></mxGeometry>',
    )


def lifelines(p, cols, top=90, gap=270, x0=60, height=780):
    xs = []
    for i, (n, c) in enumerate(cols):
        x = x0 + i * gap
        xs.append(x + 90)
        p.box(f"<b>{n}</b>", x, top, 180, 40, c)
        p.add(f"line;strokeWidth=1;direction=south;html=1;dashed=1;strokeColor={GREY};", "", x + 89, top + 40, 2, height)
    return xs


# ---------- 1. Context ----------
p = Page("ctx", "1 System context", 1450, 700)
p.title(
    "System context (C4 level 1)",
    "The model writes an extraction template once per layout; a cheap runner applies it to every page",
)
eng = p.person("Data engineer", 60, 160)
ops = p.person("On-call (drift alerts)", 60, 420)
app = p.box("<b>Template scraper</b><br>generate, validate, version,<br>run, detect drift, repair", 420, 290, 320, 110, OURS)
sites = p.box("<b>Target websites</b><br>listing pages; some need JavaScript", 880, 120, 300, 60, EXT)
claude = p.box("<b>Claude API</b><br>claude-opus-5-5 (production)", 880, 230, 300, 60, EXT)
ollama = p.box("<b>Ollama (GPU)</b><br>qwen3.5:4b, thinking on, local", 880, 330, 300, 60, EXT)
sink = p.box("<b>Downstream</b><br>JSON lines per run", 880, 440, 300, 60, EXT)
p.arrow(eng, app, "site + schema + 2 sample URLs")
p.arrow(ops, app, "runs, fill rates, repairs")
p.arrow(app, sites, "HTTP / headless Chromium")
p.arrow(app, claude, "only on new layouts")
p.arrow(app, ollama, "only on new layouts")
p.arrow(app, sink, "records")
p.legend(1220, 520)
pages.append(p)

# ---------- 2. Containers ----------
p = Page("cnt", "2 Containers", 1500, 820)
p.title("Containers (C4 level 2)", "compose.yaml: api, worker, web, db, testweb, ollama")
user = p.person("Engineer", 50, 330)
web = p.box("<b>Web</b> React 19 + shadcn/ui<br>sites, template diffs, runs, cost", 230, 300, 280, 80, OURS)
api = p.box("<b>API</b> FastAPI<br>onboard, run, report, /metrics", 600, 300, 260, 80, OURS)
gen = p.box("<b>generate / repair</b><br>reduce HTML, prompt, check,<br>feedback x4, merge", 600, 120, 260, 80, OURS)
rust = p.box("<b>Rust runner</b><br>scraper + reqwest, 32 concurrent", 600, 480, 260, 70, OURS)
pyr = p.box("<b>Python runner</b><br>selectolax; Playwright for JS sites", 600, 600, 260, 70, OURS)
worker = p.box("<b>Repair worker</b><br>claims drift events (SKIP LOCKED)", 950, 120, 260, 70, OURS)
db = p.db("<b>Postgres 17</b><br>sites, templates (versions),<br>runs, drift_events", 980, 330, 220, 110)
llm = p.box("<b>Claude / Ollama</b>", 1260, 140, 200, 50, EXT)
sitesx = p.box("<b>Websites</b>", 1260, 540, 200, 50, EXT)
for a, b, t in [
    (user, web, "HTTPS"),
    (web, api, "/api"),
    (api, gen, "new site"),
    (api, rust, "run (HTTP sites)"),
    (api, pyr, "run (browser sites)"),
    (api, db, "psycopg pool"),
    (worker, db, "claim, store v+1"),
    (worker, gen, "repair"),
    (gen, llm, "structured output"),
    (rust, sitesx, "GET, retries"),
    (pyr, sitesx, "GET / Chromium"),
]:
    p.arrow(a, b, t)
p.legend(1260, 640)
pages.append(p)

# ---------- 3. Deployment ----------
p = Page("dep", "3 Deployment (AWS)", 1500, 820)
p.title("Deployment on AWS", "deploy/terraform: ECS Fargate api + worker, scheduled runs, RDS Postgres, S3 for records")
p.aws_group("cloud", "AWS Cloud", 40, 90, 1420, 700, "#232F3E")
p.aws_group("vpc", "VPC (2 AZs)", 80, 150, 1000, 600, AWS_NET)
alb = p.aws("application_load_balancer", "ALB :443", 160, 220, AWS_NET)
apis = p.aws("fargate", "api x2", 160, 400, AWS_COMPUTE)
wk = p.aws("fargate", "repair worker x1", 420, 400, AWS_COMPUTE)
runs = p.aws("fargate", "scheduled run tasks<br>(EventBridge, per site)", 680, 400, AWS_COMPUTE)
rds = p.aws("rds", "RDS Postgres 17", 420, 620, AWS_DB)
s3 = p.aws("simple_storage_service", "S3 records bucket<br>(JSONL per run)", 1180, 400, AWS_STORAGE)
sm = p.aws("secrets_manager", "Secrets Manager", 1180, 230, AWS_SEC)
cw = p.aws("cloudwatch", "logs, drift alarm", 1180, 580, AWS_MGMT)
for a, b, t in [(alb, apis, "HTTPS"), (apis, rds, "5432"), (wk, rds, "5432"), (runs, rds, "5432"), (runs, s3, "records")]:
    p.arrow(a, b, t)
p.arrow(sm, apis, "env", dashed=True, points=[(1207, 330), (187, 330)])
pages.append(p)

# ---------- 4. Data flow ----------
p = Page("df", "4 Data flow", 1500, 700)
p.title("Data flow: sample pages to records", "The model is on the top row only; the bottom row runs on every page")
a1 = p.box("2 sample URLs + schema", 40, 130, 190, 50, EXT)
a2 = p.box("fetch: HTTP, or Chromium<br>if JS builds the page", 280, 130, 200, 50, OURS)
a3 = p.box("reduce HTML<br>6.7 KB to 2.7 KB", 530, 130, 180, 50, OURS)
a4 = p.box("model writes template", 760, 130, 180, 50, EXT)
a5 = p.box("run on samples + checks<br>(fill, shape, invariants)", 990, 130, 200, 50, OURS)
a6 = p.db("templates v1..vN", 1240, 115, 170, 80)
b1 = p.box("page URLs (crawl next links)", 40, 380, 190, 50, EXT)
b2 = p.box("runner applies active template", 280, 380, 220, 50, OURS)
b3 = p.box("records JSONL", 560, 380, 160, 50, DATA)
b4 = p.box("fill rates per field", 770, 380, 180, 50, OURS)
b5 = p.box("drift? (required < 90%,<br>empty pages > 10%)", 1000, 380, 200, 50, OURS)
b6 = p.queue("drift_events (repair queue)", 1240, 380, 190, 50)
for x, y, t in [
    (a1, a2, ""),
    (a2, a3, "HTML"),
    (a3, a4, "prompt"),
    (a4, a5, "template"),
    (a5, a6, "passes"),
    (b1, b2, ""),
    (b2, b3, ""),
    (b3, b4, ""),
    (b4, b5, ""),
    (b5, b6, "yes"),
]:
    p.arrow(x, y, t)
p.arrow(a5, a4, "problems + raw values (max 4)", RED, points=[(1090, 90), (850, 90)])
p.arrow(a6, b2, "active version", dashed=True, points=[(1325, 290), (390, 290)])
p.arrow(b6, a4, "repair with old template", RED, dashed=True, points=[(1335, 330), (850, 330)])
pages.append(p)

# ---------- 5. Sequence ----------
p = Page("seq", "5 Sequence: drift and repair", 1600, 900)
p.title("Sequence: a site redesign, detected and repaired (failure paths in red)", "")
cols = [("Scheduler", EXT), ("API", OURS), ("Runner", OURS), ("Postgres", DATA), ("Worker", OURS), ("Model", EXT)]
xs = lifelines(p, cols, gap=250, height=780)
y = 160
for a, b, t, c in [
    (0, 1, "run site (crawl pages)", "#212529"),
    (1, 3, "load active template v1", "#212529"),
    (1, 2, "apply v1 to 25 pages", "#212529"),
    (2, 1, "0 items, fill 0%", RED),
    (1, 3, "INSERT run drift=true + drift_event (one open per site)", "#212529"),
    (4, 3, "claim event FOR UPDATE SKIP LOCKED, lease 15 min", "#212529"),
    (4, 5, "repair: old template + problems + 2 new pages", "#212529"),
    (5, 4, "template v2", "#212529"),
    (4, 4, "run v2 on samples: checks fail", RED),
    (4, 5, "feedback with raw values (max 4 attempts)", RED),
    (5, 4, "fixed template", "#212529"),
    (4, 3, "retire v1, activate v2 (one tx); event repaired", "#212529"),
    (0, 1, "next run", "#212529"),
    (1, 2, "apply v2: 500 items, fill 100%", "#212529"),
    (4, 3, "worker crashed mid-repair: lease expires, another worker reclaims", RED),
    (4, 3, "3 failed attempts: event failed, alert", RED),
]:
    msg(p, xs, a, b, t, y, c)
    y += 42
pages.append(p)

# ---------- 6. Use cases ----------
p = Page("uc", "6 Use cases", 1300, 700)
p.title("Use cases", "")
eng = p.person("Data engineer", 60, 200)
ops = p.person("On-call", 60, 460)
sysb = p.group("Template scraper", 260, 90, 760, 580, OURS, dashed=False)
uc = {}
for i, t in enumerate(
    [
        "Onboard a site (schema + samples)",
        "Review template versions and diffs",
        "Run a crawl (Rust or Python runner)",
        "See fill rates per run",
        "Get drift alerts and repaired versions",
        "Compare cost per 1,000 pages",
    ]
):
    uc[t] = p.add(
        f"ellipse;html=1;whiteSpace=wrap;fillColor={FILL[OURS]};strokeColor={OURS};fontSize=11;",
        t,
        320 + (i % 2) * 360,
        140 + (i // 2) * 160,
        300,
        64,
    )
for t in [
    "Onboard a site (schema + samples)",
    "Review template versions and diffs",
    "Run a crawl (Rust or Python runner)",
    "Compare cost per 1,000 pages",
]:
    p.line(eng, uc[t])
for t in ["See fill rates per run", "Get drift alerts and repaired versions"]:
    p.line(ops, uc[t])
pages.append(p)

# ---------- 7. Modules ----------
p = Page("mod", "7 Modules", 1500, 760)
p.title("Modules (src/template_scraper and runner/)", "")
m = {
    "api": (60, 120, "<b>api.py</b> FastAPI"),
    "worker": (60, 300, "<b>worker.py</b> repair loop"),
    "service": (400, 210, "<b>service.py</b><br>onboard, run, drift, repair"),
    "generate": (740, 90, "<b>generate.py</b><br>prompt, feedback, merge"),
    "validate": (740, 250, "<b>validate.py</b> checks"),
    "reduce": (1080, 90, "<b>reduce.py</b> page shrinker"),
    "extract": (1080, 250, "<b>extract.py</b> Python runner"),
    "llm": (740, 410, "<b>llm.py</b> Claude / Ollama / replay"),
    "sampler": (400, 410, "<b>sampler.py</b> HTTP / Chromium"),
    "db": (60, 480, "<b>db.py</b> store DDL"),
    "template": (1080, 410, "<b>template.py</b> format"),
    "rust": (1080, 570, "<b>runner/</b> Rust: template.rs, extract.rs"),
}
mid = {k: p.box(t, x, y, 260, 60, OURS) for k, (x, y, t) in m.items()}
for a, b in [
    ("api", "service"),
    ("worker", "service"),
    ("service", "generate"),
    ("service", "sampler"),
    ("service", "db"),
    ("service", "extract"),
    ("generate", "validate"),
    ("generate", "reduce"),
    ("generate", "llm"),
    ("generate", "extract"),
    ("extract", "template"),
    ("rust", "template"),
    ("service", "rust"),
]:
    p.arrow(mid[a], mid[b])
pages.append(p)

# ---------- 8. ERD ----------
p = Page("erd", "8 ERD", 1400, 700)
p.title("Data model (Postgres)", "")
t1 = p.table(
    "sites", ["id PK", "kind (schema)", "start_url", "sample_urls jsonb", "render CHECK http|browser"], 60, 120, DATA, 230
)
t2 = p.table(
    "templates",
    [
        "id PK",
        "site_id FK",
        "version (UNIQUE per site)",
        "template jsonb",
        "status: one active per site",
        "source generate|repair|manual",
        "model, attempts",
        "input/output tokens, usd",
        "validation jsonb",
    ],
    400,
    100,
    DATA,
    260,
)
t3 = p.table(
    "runs",
    [
        "id PK",
        "site_id FK",
        "template_version",
        "runner rust|python",
        "pages, items, empty_pages",
        "fill jsonb",
        "seconds, drift",
    ],
    760,
    100,
    DATA,
    240,
)
t4 = p.table(
    "drift_events",
    [
        "id PK",
        "site_id FK",
        "run_id FK",
        "problems jsonb",
        "status open|repairing|repaired|failed",
        "one open per site",
        "attempts, locked_until",
    ],
    760,
    400,
    DATA,
    260,
)
for a, b, lbl in [(t2, t1, "n:1"), (t3, t1, "n:1"), (t4, t3, "n:1"), (t4, t1, "n:1")]:
    p.arrow(a, b, lbl)
pages.append(p)

# ---------- 9. State machines ----------
p = Page("sm", "9 State machines", 1400, 640)
p.title("State machines", "templates.status (top) and drift_events.status (bottom)")
d0 = p.dot(50, 165)
cand = p.state("candidate (in memory)", 120, 150, OURS, 170)
act = p.state("active", 400, 90, DATA)
rej = p.state("rejected<br>(failed checks)", 400, 220, RED)
ret = p.state("retired", 680, 90, INFRA)
p.arrow(d0, cand, "")
p.arrow(cand, act, "checks pass")
p.arrow(cand, rej, "4 attempts + merge failed")
p.arrow(act, ret, "repair activates v+1")
e0 = p.dot(50, 455)
op = p.state("open", 120, 440, EXT)
rp = p.state("repairing<br>(lease 15 min)", 380, 440, OURS)
done = p.state("repaired", 660, 380, DATA)
fl = p.state("failed (alert)", 660, 520, RED)
p.arrow(e0, op, "drift found")
p.arrow(op, rp, "claimed")
p.arrow(rp, done, "new version active")
p.arrow(rp, op, "attempt failed (< 3)", dashed=True, points=[(455, 410), (195, 410)])
p.arrow(rp, fl, "3rd failure")
p.arrow(rp, rp, "lease expired: reclaimed", dashed=True, points=[(455, 520), (520, 520)])
pages.append(p)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text('<mxfile host="generate_diagrams.py">' + "".join(pg.xml() for pg in pages) + "</mxfile>\n", encoding="utf-8")
print(f"{OUT}: {len(pages)} pages")
