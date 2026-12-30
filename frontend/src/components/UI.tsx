import React from "react";

export function Badge({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: "neutral" | "cobalt" | "amber" | "emerald" | "crimson";
}) {
  const styles: Record<string, string> = {
    neutral: "bg-surface text-muted border-rule",
    cobalt: "bg-cobalt/15 text-blue-300 border-cobalt/30",
    amber: "bg-amber/15 text-amber border-amber/30",
    emerald: "bg-emerald/15 text-emerald border-emerald/30",
    crimson: "bg-crimson/15 text-crimson border-crimson/30",
  };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${styles[tone]}`}>
      {children}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  if (["indexed", "completed", "healthy", "ready", "verified", "success", "active"].includes(s)) {
    return <Badge tone="emerald">{status}</Badge>;
  }
  if (["processing", "queued", "running", "pending"].includes(s)) {
    return <Badge tone="cobalt">{status}</Badge>;
  }
  if (["failed", "unhealthy", "denied", "error", "deleted", "failure"].includes(s)) {
    return <Badge tone="crimson">{status}</Badge>;
  }
  if (["restricted", "owner_only", "degraded", "superseded"].includes(s)) {
    return <Badge tone="amber">{status}</Badge>;
  }
  return <Badge>{status}</Badge>;
}

export function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string | number;
  sub?: string;
  accent?: "cobalt" | "amber" | "emerald" | "crimson";
}) {
  const accentColor = accent === "amber" ? "text-amber" : accent === "emerald" ? "text-emerald" : accent === "crimson" ? "text-crimson" : "text-ink";
  return (
    <div className="panel-card p-4">
      <div className="text-xs text-muted">{label}</div>
      <div className={`mt-1 text-2xl font-semibold font-mono ${accentColor}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pb-4 border-b border-rule mb-5">
      <div>
        <h1 className="text-xl font-semibold text-ink tracking-tight">{title}</h1>
        {subtitle && <p className="text-sm text-muted mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="panel-card p-10 text-center">
      <p className="text-sm font-medium text-ink">{title}</p>
      <p className="text-sm text-muted mt-1 max-w-md mx-auto">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingSpinner({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-sm text-muted">
      <span className="h-4 w-4 rounded-full border-2 border-rule border-t-cobalt animate-spin" />
      <span>{label}</span>
    </div>
  );
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
