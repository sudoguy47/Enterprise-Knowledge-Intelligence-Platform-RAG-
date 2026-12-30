import React, { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { IngestionJobItem } from "../types/api";
import { LoadingSpinner, PageHeader, StatusBadge } from "../components/UI";

export function IngestionMonitorPage() {
  const [jobs, setJobs] = useState<IngestionJobItem[]>([]);
  const [selected, setSelected] = useState<IngestionJobItem | null>(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    apiRequest("/api/v1/ingestion/jobs?limit=50")
      .then((res) => {
        setJobs(res.items || []);
        if (!selected && res.items?.length) setSelected(res.items[0]);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const retry = async (jobId: string) => {
    await apiRequest(`/api/v1/ingestion/jobs/${jobId}/retry`, { method: "POST" });
    load();
  };

  return (
    <div>
      <PageHeader
        title="Ingestion Processing Monitor"
        subtitle="20-stage idempotent pipeline execution history and per-stage latency."
        actions={
          <button onClick={load} className="btn-secondary">
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        }
      />

      {loading ? (
        <LoadingSpinner />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="panel-card overflow-hidden">
            <div className="px-3 py-2 border-b border-rule text-xs font-semibold text-muted">
              Jobs ({jobs.length})
            </div>
            <div className="divide-y divide-rule/60 max-h-[560px] overflow-y-auto">
              {jobs.map((j) => (
                <button
                  key={j.id}
                  onClick={() => setSelected(j)}
                  className={`w-full text-left p-3 text-xs transition-colors ${
                    selected?.id === j.id ? "bg-cobalt/10" : "hover:bg-surface/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-medium text-ink truncate">{j.document_title || j.filename}</span>
                    <StatusBadge status={j.status} />
                  </div>
                  <div className="w-full h-1.5 bg-canvas rounded overflow-hidden my-1.5">
                    <div
                      className={`h-full ${j.status === "failed" ? "bg-crimson" : "bg-emerald"}`}
                      style={{ width: `${j.progress_pct}%` }}
                    />
                  </div>
                  <div className="flex justify-between font-mono text-[11px] text-muted">
                    <span>{j.current_stage}</span>
                    <span>{j.total_duration_ms.toFixed(0)} ms</span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="panel-card p-4 lg:col-span-2">
            {!selected ? (
              <p className="text-xs text-muted py-12 text-center">Select a job to inspect all 20 stages.</p>
            ) : (
              <div>
                <div className="flex items-center justify-between pb-3 border-b border-rule mb-3">
                  <div>
                    <h2 className="text-sm font-semibold">{selected.document_title || selected.filename}</h2>
                    <div className="font-mono text-[11px] text-muted mt-0.5">
                      Job {selected.id} · Retries: {selected.retry_count} · Total: {selected.total_duration_ms.toFixed(1)} ms
                    </div>
                  </div>
                  {selected.status === "failed" && (
                    <button onClick={() => retry(selected.id)} className="btn-primary text-xs">
                      Retry job
                    </button>
                  )}
                </div>

                {selected.error_message && (
                  <div className="mb-3 p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson font-mono">
                    Failed at {selected.error_stage}: {selected.error_message}
                  </div>
                )}

                <div className="space-y-1 max-h-[460px] overflow-y-auto pr-1">
                  {(selected.stage_history || []).map((st, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between gap-3 px-2.5 py-1.5 rounded bg-canvas border border-rule text-xs"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald shrink-0" />
                        <span className="font-mono text-ink shrink-0">{st.stage}</span>
                        <span className="text-muted truncate">{st.detail}</span>
                      </div>
                      <span className="font-mono text-[11px] text-muted shrink-0">
                        {st.duration_ms.toFixed(1)} ms
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
