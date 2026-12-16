import { useEffect, useState } from "react";
import { StatusBadge } from "@/components/StatusBadge";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, type SiteRow } from "@/lib/api";

export function SitesPage({ onOpen }: { onOpen: (id: string) => void }) {
  const [rows, setRows] = useState<SiteRow[]>([]);
  useEffect(() => {
    api.sites().then(setRows);
  }, []);
  const pages = rows.reduce((s, r) => s + Number(r.pages), 0);
  const usd = rows.reduce((s, r) => s + Number(r.template_usd), 0);
  const versions = rows.reduce((s, r) => s + Number(r.versions), 0);
  const drift = rows.reduce((s, r) => s + Number(r.drift_events), 0);
  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-4 sm:grid-cols-4">
        {[
          ["Sites", rows.length],
          ["Template versions written", versions],
          ["Pages extracted", pages.toLocaleString("en-US")],
          ["Layout changes repaired", drift],
        ].map(([k, v]) => (
          <Card key={k}>
            <CardHeader>
              <CardDescription>{k}</CardDescription>
              <CardTitle className="text-2xl tabular-nums">{v}</CardTitle>
            </CardHeader>
          </Card>
        ))}
      </div>
      <div className="rounded-lg border bg-background">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Site</TableHead>
              <TableHead>Schema</TableHead>
              <TableHead>Fetch</TableHead>
              <TableHead>Active template</TableHead>
              <TableHead className="text-right">Versions</TableHead>
              <TableHead className="text-right">Pages</TableHead>
              <TableHead className="text-right">Model cost so far</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.id} className="cursor-pointer" onClick={() => onOpen(r.id)}>
                <TableCell className="font-medium">{r.id}</TableCell>
                <TableCell>{r.kind}</TableCell>
                <TableCell>{r.render === "browser" ? <StatusBadge status="drift" label="browser" /> : "http"}</TableCell>
                <TableCell>{r.active_version ? <StatusBadge status="active" label={`v${r.active_version}`} /> : <StatusBadge status="failed" label="none" />}</TableCell>
                <TableCell className="text-right tabular-nums">{r.versions}</TableCell>
                <TableCell className="text-right tabular-nums">{Number(r.pages).toLocaleString("en-US")}</TableCell>
                <TableCell className="text-right tabular-nums">${Number(r.template_usd).toFixed(4)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="text-xs text-muted-foreground">Total model cost for all templates: ${usd.toFixed(4)} (local model: $0 per token; Claude prices in the cost tab).</p>
    </div>
  );
}
