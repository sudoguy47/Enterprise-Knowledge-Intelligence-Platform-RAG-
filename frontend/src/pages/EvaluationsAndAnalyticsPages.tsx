import React, { useEffect, useState } from "react";
import { Play } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { EvalRunItem } from "../types/api";
import { Badge, LoadingSpinner, PageHeader, StatCard, StatusBadge } from "../components/UI";

export function EvaluationsPage() {
  const [datasets, setDatasets] = useState<any[]>([]);
  const [runs, setRuns] = useState<EvalRunItem[]>([]);
  const [selectedDs, setSelectedDs] = useState("");
  const [runName, setRunName] = useState("Hybrid_RRF_Check");
  const [retrievalMode, setRetrievalMode] = useState("hybrid");
  const [backend, setBackend] = useState("qdrant");
  const [rerank, setRerank] = useState(true);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    Promise.all([
      apiRequest("/api/v1/evaluations/datasets"),
      apiRequest("/api/v1/evaluations/runs"),
    ])
      .then(([ds, rn]) => {
        setDatasets(ds.items || []);
        setRuns(rn.items || []);
        if (!selectedDs && ds.items?.length) setSelectedDs(ds.items[0].id);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const triggerRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDs) return;
    setBusy(true);
    try {
      await apiRequest("/api/v1/evaluations/runs", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: selectedDs,
          name: runName,
          retrieval_mode: retrievalMode,
          vector_backend: backend,
          rerank,
        }),
      });
      load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Evaluation & Benchmark Dashboard"
        subtitle="Independent retrieval metrics (Precision, Recall, HitRate, MRR, NDCG) and generation grounding metrics."
      />

      {datasets.length > 0 && (
        <form onSubmit={triggerRun} className="panel-card p-4 mb-4 flex flex-wrap gap-2 items-end">
          <div className="flex-1 min-w-[200px]">
            <label className="block text-xs text-muted mb-1">Golden dataset</label>
            <select value={selectedDs} onChange={(e) => setSelectedDs(e.target.value)} className="input-field">
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.case_count} cases)</option>
              ))}
            </select>
          </div>
          <div className="w-48">
            <label className="block text-xs text-muted mb-1">Experiment name</label>
            <input value={runName} onChange={(e) => setRunName(e.target.value)} className="input-field" />
          </div>
          <select value={retrievalMode} onChange={(e) => setRetrievalMode(e.target.value)} className="input-field w-28">
            <option value="hybrid">hybrid</option>
            <option value="dense">dense</option>
            <option value="sparse">sparse</option>
          </select>
          <select value={backend} onChange={(e) => setBackend(e.target.value)} className="input-field w-28 font-mono">
            <option value="qdrant">qdrant</option>
            <option value="pgvector">pgvector</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-muted pb-2">
            <input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} /> Rerank
          </label>
          <button type="submit" disabled={busy} className="btn-primary">
            <Play className="w-4 h-4" /> {busy ? "Evaluating..." : "Run benchmark"}
          </button>
        </form>
      )}

      {loading ? (
        <LoadingSpinner />
      ) : (
        <div className="panel-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-muted border-b border-rule bg-surface/40">
                <th className="py-2.5 px-3 font-medium">Experiment</th>
                <th className="py-2.5 px-2 text-right font-medium">P@3</th>
                <th className="py-2.5 px-2 text-right font-medium">R@5</th>
                <th className="py-2.5 px-2 text-right font-medium">HitRate@5</th>
                <th className="py-2.5 px-2 text-right font-medium">MRR</th>
                <th className="py-2.5 px-2 text-right font-medium">NDCG@5</th>
                <th className="py-2.5 px-2 text-right font-medium">Faithfulness</th>
                <th className="py-2.5 px-2 text-right font-medium">Cit Acc</th>
                <th className="py-2.5 px-2 text-right font-medium">Halluc.</th>
                <th className="py-2.5 px-3 text-right font-medium">Avg ms</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule/60 font-mono">
              {runs.map((r) => (
                <tr key={r.id} className="hover:bg-surface/30">
                  <td className="py-2.5 px-3 font-sans">
                    <div className="font-medium text-ink">{r.name}</div>
                    <div className="text-[10px] font-mono text-muted">
                      {String(r.config_json.retrieval_mode)} · {String(r.config_json.vector_backend)} · {r.config_json.rerank ? "rerank" : "no-rr"}
                    </div>
                  </td>
                  <td className="py-2.5 px-2 text-right">{r.retrieval_metrics.precision_at_3?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right">{r.retrieval_metrics.recall_at_5?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right text-emerald">{r.retrieval_metrics.hit_rate_at_5?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right">{r.retrieval_metrics.mrr?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right">{r.retrieval_metrics.ndcg_at_5?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right">{r.generation_metrics.faithfulness?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right text-amber">{r.generation_metrics.citation_accuracy?.toFixed(3)}</td>
                  <td className="py-2.5 px-2 text-right text-crimson">{r.generation_metrics.hallucination_rate?.toFixed(3)}</td>
                  <td className="py-2.5 px-3 text-right text-muted">{r.avg_latency_ms?.toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {runs.length === 0 && (
            <div className="p-8 text-center text-xs text-muted">No benchmark runs recorded yet.</div>
          )}
        </div>
      )}
    </div>
  );
}

export function AnalyticsPage() {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiRequest("/api/v1/analytics/overview").then(setData);
  }, []);

  if (!data) return <LoadingSpinner />;
  const obs = data.observability || {};
  const latEntries = Object.entries(obs.latency_ms || {}) as Array<[string, any]>;

  return (
    <div>
      <PageHeader title="Analytics & Observability" subtitle="Token consumption, stage latency percentiles, cache hit rates, and feedback." />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-5">
        <StatCard label="Prompt Tokens" value={obs.tokens?.prompt_tokens ?? 0} />
        <StatCard label="Completion Tokens" value={obs.tokens?.completion_tokens ?? 0} />
        <StatCard label="Cache Hit Rate" value={`${((obs.cache_hit_rate || 0) * 100).toFixed(1)}%`} accent="emerald" />
        <StatCard
          label="Feedback Satisfaction"
          value={data.usage?.feedback_satisfaction !== null ? `${(data.usage.feedback_satisfaction * 100).toFixed(0)}%` : "—"}
          sub={`${data.usage?.feedback_positive || 0} up / ${data.usage?.feedback_negative || 0} down`}
          accent="amber"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="panel-card p-4">
          <h2 className="text-sm font-semibold mb-3">Stage Latency Percentiles (ms)</h2>
          <table className="w-full text-xs font-mono">
            <thead>
              <tr className="text-left text-muted border-b border-rule">
                <th className="py-2 font-sans">Stage</th>
                <th className="py-2 text-right">Count</th>
                <th className="py-2 text-right">Avg</th>
                <th className="py-2 text-right">P50</th>
                <th className="py-2 text-right">P95</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule/60">
              {latEntries.map(([stage, stats]) => (
                <tr key={stage}>
                  <td className="py-2 text-ink">{stage}</td>
                  <td className="py-2 text-right text-muted">{stats.count}</td>
                  <td className="py-2 text-right">{stats.avg_ms}</td>
                  <td className="py-2 text-right text-emerald">{stats.p50_ms}</td>
                  <td className="py-2 text-right text-amber">{stats.p95_ms}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="panel-card p-4">
          <h2 className="text-sm font-semibold mb-3">Operational Counters</h2>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {Object.entries(obs.counters || {}).map(([k, v]) => (
              <div key={k} className="p-2.5 rounded bg-canvas border border-rule flex justify-between font-mono">
                <span className="text-muted truncate pr-2">{k}</span>
                <span className="text-ink">{String(v)}</span>
              </div>
            ))}
          </div>
          <div className="mt-4 pt-3 border-t border-rule flex items-center justify-between text-xs">
            <span className="text-muted">Process uptime</span>
            <Badge tone="emerald">{obs.uptime_seconds}s</Badge>
          </div>
          <div className="mt-2 flex items-center justify-between text-xs">
            <span className="text-muted">Prometheus scrape endpoint</span>
            <StatusBadge status="ready" />
          </div>
        </div>
      </div>
    </div>
  );
}
