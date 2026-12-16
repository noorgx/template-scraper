import { useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type EvalResults } from "@/lib/api";

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

export function EvalPage() {
  const [e, setE] = useState<EvalResults | null>(null);
  useEffect(() => {
    api.evalResults().then(setE);
  }, []);
  if (!e) return null;
  const sites = Object.keys(e.generate);
  const avg = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length);
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <Card><CardHeader><CardDescription>Templates: record accuracy, 6 sites x 500 items</CardDescription><CardTitle className="text-2xl">{pct(avg(sites.map((s) => e.generate[s].record_exact)))}</CardTitle></CardHeader></Card>
        <Card><CardHeader><CardDescription>Layout changes detected and repaired</CardDescription><CardTitle className="text-2xl">{Object.values(e.drift).filter((d) => d.repaired).length} / {Object.keys(e.drift).length}</CardTitle></CardHeader></Card>
        <Card><CardHeader><CardDescription>Model on every page: record accuracy (5 pages per site)</CardDescription><CardTitle className="text-2xl">{pct(avg(Object.values(e.baseline).map((b) => b.record_exact)))}</CardTitle></CardHeader></Card>
      </div>
      <div className="rounded-lg border bg-background">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Site</TableHead><TableHead>Template</TableHead><TableHead className="text-right">Attempts</TableHead>
              <TableHead className="text-right">Records exact</TableHead><TableHead className="text-right">Fields</TableHead>
              <TableHead className="text-right">Tokens (once)</TableHead><TableHead>After redesign</TableHead>
              <TableHead className="text-right">Model per page: records exact</TableHead><TableHead className="text-right">Tokens per page</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {sites.map((s) => {
              const g = e.generate[s];
              const d = e.drift[s];
              const b = e.baseline[s];
              return (
                <TableRow key={s}>
                  <TableCell className="font-medium">{s}</TableCell>
                  <TableCell><StatusBadge status={g.ok ? "ok" : "failed"} label={g.ok ? "passed checks" : "failed"} /></TableCell>
                  <TableCell className="text-right tabular-nums">{g.attempts}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(g.record_exact)}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(g.field_accuracy)}</TableCell>
                  <TableCell className="text-right tabular-nums">{(g.input + g.output).toLocaleString("en-US")}</TableCell>
                  <TableCell className="text-xs">{d ? `${d.detected ? "flagged" : "missed"}, ${d.repaired ? `repaired: ${pct(d.record_exact)}` : "not repaired"}` : "-"}</TableCell>
                  <TableCell className="text-right tabular-nums">{b ? pct(b.record_exact) : "-"}</TableCell>
                  <TableCell className="text-right tabular-nums">{b ? Math.round((b.input + b.output) / 5).toLocaleString("en-US") : "-"}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
      <div>
        <h2 className="mb-2 text-sm font-medium">Cost per 1,000 pages (site crawled 25,000 pages a month, one layout change a month)</h2>
        <div className="rounded-lg border bg-background">
          <Table>
            <TableHeader><TableRow><TableHead>Model</TableHead><TableHead className="text-right">Templates</TableHead><TableHead className="text-right">Model on every page</TableHead><TableHead className="text-right">Ratio</TableHead></TableRow></TableHeader>
            <TableBody>
              {Object.entries(e.cost.by_model).map(([m, c]) => (
                <TableRow key={m}>
                  <TableCell>{m}</TableCell>
                  <TableCell className="text-right tabular-nums">${c.template_usd_per_1000_pages.toFixed(4)}</TableCell>
                  <TableCell className="text-right tabular-nums">${c.llm_every_page_usd_per_1000_pages.toFixed(2)}</TableCell>
                  <TableCell className="text-right tabular-nums">{Math.round(c.llm_every_page_usd_per_1000_pages / Math.max(1e-9, c.template_usd_per_1000_pages)).toLocaleString("en-US")}x</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
}
