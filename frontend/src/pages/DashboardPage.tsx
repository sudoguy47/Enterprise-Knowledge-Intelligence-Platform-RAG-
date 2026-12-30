import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquareText, Upload } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { LoadingSpinner, PageHeader, StatCard, StatusBadge } from "../components/UI";

export function DashboardPage() {
  const [data, setData] = useState<any>(null);
  const [jobs, setJobs] = useState<any[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([
      apiRequest("/api/v1/analytics/overview"),
      apiRequest("/api/v1/ingestion/jobs?limit=6"),
    ])
      .then(([ov, j]) => {
        setData(ov);
        setJobs(j.items || []);
      })
      .catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="panel-card p-6 text-sm text-crimson">{error}</div>;
  if (!data) return <LoadingSpinner label="Loading workspace telemetry..." />;

  const c = data.corpus;
  const u = data.usage;
  const ev = data.latest_evaluation;

  return (
    <div>
      <PageHeader
        title="Workspace Overview"
        subtitle="Corpus readiness, retrieval benchmarks, and ingestion activity."
        actions={
          <>
            <Link to="/documents/upload" className="btn-secondary">
              <Upload className="w-4 h-4" /> Upload
            </Link>
            <Link to="/chat" className="btn-primary">
              <MessageSquareText className="w-4 h-4" /> Ask Knowledge Base
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <StatCard label="Indexed Documents" value={`${c.documents_indexed}/${c.documents_total}`} sub={`${c.collections} collections`} accent="emerald" />
        <StatCard label="Leaf Chunks Indexed" value={c.chunks_indexed} sub="Dual Qdrant + pgvector" />
        <StatCard label="Knowledge Graph" value={c.kg_entities} sub={`${c.kg_relationships} relationships`} accent="cobalt" />
        <StatCard label="Citations Issued" value={u.citations_issued} sub={`${u.assistant_answers} answers`} accent="amber" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="panel-card p-4 lg:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-ink">Recent Ingestion Jobs</h2>
            <Link to="/ingestion" className="text-xs text-blue-400 hover:underline">
              View monitor
            </Link>
          </div>
          {jobs.length === 0 ? (
            <p className="text-xs text-muted py-6">No ingestion jobs yet. Upload a document to start the 20-stage pipeline.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-muted border-b border-rule">
                    <th className="py-2 pr-3 font-medium">Document</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 pr-3 font-medium">Stage</th>
                    <th className="py-2 text-right font-medium">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule/60">
                  {jobs.map((j) => (
                    <tr key={j.id}>
                      <td className="py-2 pr-3 text-ink font-medium truncate max-w-[200px]">
                        {j.document_title || j.filename}
                      </td>
                      <td className="py-2 pr-3">
                        <StatusBadge status={j.status} />
                      </td>
                      <td className="py-2 pr-3 font-mono text-muted">{j.current_stage}</td>
                      <td className="py-2 text-right font-mono text-muted">
                        {j.total_duration_ms ? `${j.total_duration_ms.toFixed(0)} ms` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="panel-card p-4">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-ink">Latest Evaluation</h2>
            <Link to="/evaluations" className="text-xs text-blue-400 hover:underline">
              Compare runs
            </Link>
          </div>
          {ev ? (
            <div className="space-y-3">
              <div className="text-xs font-mono text-amber">{ev.name}</div>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="p-2 rounded bg-canvas border border-rule">
                  <div className="text-muted">HitRate@5</div>
                  <div className="font-mono text-base text-emerald">{(ev.retrieval_metrics.hit_rate_at_5 * 100).toFixed(1)}%</div>
                </div>
                <div className="p-2 rounded bg-canvas border border-rule">
                  <div className="text-muted">MRR</div>
                  <div className="font-mono text-base text-ink">{ev.retrieval_metrics.mrr?.toFixed(3)}</div>
                </div>
                <div className="p-2 rounded bg-canvas border border-rule">
                  <div className="text-muted">NDCG@5</div>
                  <div className="font-mono text-base text-ink">{ev.retrieval_metrics.ndcg_at_5?.toFixed(3)}</div>
                </div>
                <div className="p-2 rounded bg-canvas border border-rule">
                  <div className="text-muted">Citation Acc</div>
                  <div className="font-mono text-base text-amber">{(ev.generation_metrics.citation_accuracy * 100).toFixed(1)}%</div>
                </div>
              </div>
              <div className="text-xs text-muted font-mono">
                Avg latency: {ev.avg_latency_ms?.toFixed(0)} ms
              </div>
            </div>
          ) : (
            <p className="text-xs text-muted py-6">No benchmark runs recorded yet.</p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-4">
        <div className="panel-card p-4">
          <h2 className="text-sm font-semibold text-ink mb-3">Documents by Category</h2>
          <div className="space-y-2">
            {(data.categories || []).map((cat: any) => (
              <div key={cat.name} className="flex items-center justify-between text-xs">
                <span className="text-ink/90">{cat.name}</span>
                <span className="font-mono text-muted">{cat.count}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="panel-card p-4">
          <h2 className="text-sm font-semibold text-ink mb-3">Corpus File Formats</h2>
          <div className="flex flex-wrap gap-2">
            {(data.file_types || []).map((ft: any) => (
              <div key={ft.extension} className="px-2.5 py-1.5 rounded bg-canvas border border-rule text-xs font-mono">
                .{ft.extension} <span className="text-cobalt ml-1">{ft.count}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
