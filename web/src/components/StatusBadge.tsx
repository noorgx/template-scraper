import { Badge } from "@/components/ui/badge";

const TONE: Record<string, string> = {
  active: "border-emerald-300 bg-emerald-50 text-emerald-700",
  repaired: "border-emerald-300 bg-emerald-50 text-emerald-700",
  ok: "border-emerald-300 bg-emerald-50 text-emerald-700",
  retired: "border-neutral-300 text-neutral-600",
  rejected: "border-red-300 bg-red-50 text-red-700",
  failed: "border-red-300 bg-red-50 text-red-700",
  drift: "border-amber-300 bg-amber-50 text-amber-800",
  open: "border-amber-300 bg-amber-50 text-amber-800",
  repairing: "border-sky-300 bg-sky-50 text-sky-700",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  return (
    <Badge variant="outline" className={`font-normal capitalize ${TONE[status] ?? ""}`}>
      {label ?? status}
    </Badge>
  );
}

export function Fill({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const tone = value >= 0.98 ? "bg-emerald-500" : value >= 0.9 ? "bg-amber-500" : "bg-red-500";
  return (
    <span className="inline-flex items-center gap-1.5 tabular-nums">
      <span className="h-1.5 w-10 overflow-hidden rounded bg-muted">
        <span className={`block h-full ${tone}`} style={{ width: `${pct}%` }} />
      </span>
      {pct}%
    </span>
  );
}
