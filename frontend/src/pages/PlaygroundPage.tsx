import React, { useState } from "react";
import { Play } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { MarkdownView } from "../components/MarkdownView";
import { Badge, PageHeader } from "../components/UI";

export function PlaygroundPage() {
  const [query, setQuery] = useState("What is the log retention period and how do we remediate ERR-4012?");
  const [mode, setMode] = useState("baseline");
  const [retrievalMode, setRetrievalMode] = useState("hybrid");
  const [fusion, setFusion] = useState("rrf");
  const [backend, setBackend] = useState("qdrant");
  const [rerank, setRerank] = useState(true);
  const [hyde, setHyde] = useState(false);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"reranked" | "dense" | "sparse" | "fused" | "context" | "response">("reranked");

  const run = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data = await apiRequest("/api/v1/chat/query", {
        method: "POST",
        body: JSON.stringify({
          query,
          orchestration_mode: mode,
          retrieval_mode: retrievalMode,
          fusion_method: fusion,
          vector_backend: backend,
          rerank,
          enable_hyde: hyde,
        }),
      });
      setRes(data);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const trace = res?.retrieval_trace;
  const latencies: Array<[string, number]> = res?.latency_ms
    ? (Object.entries(res.latency_ms) as Array<[string, number]>).filter(([k]) => !k.includes("total"))
    : [];
  const maxLat = Math.max(1, ...latencies.map(([, v]) => Number(v) || 0));

  return (
    <div>
      <PageHeader
        title="RAG Developer Playground"
        subtitle="Inspect query rewriting, Dense/Sparse scores, fusion ranks, Cross-Encoder scores, token budget, and latency waterfall."
      />

      {error && <div className="mb-3 p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">{error}</div>}

      <form onSubmit={run} className="panel-card p-4 mb-4 space-y-3">
        <div className="flex gap-2">
          <input value={query} onChange={(e) => setQuery(e.target.value)} className="input-field" />
          <button type="submit" disabled={busy} className="btn-primary shrink-0">
            <Play className="w-4 h-4" /> {busy ? "Running..." : "Inspect pipeline"}
          </button>
        </div>
        <div className="flex flex-wrap gap-3 text-xs items-center">
          <select value={mode} onChange={(e) => setMode(e.target.value)} className="input-field py-1 w-32">
            <option value="baseline">baseline</option>
            <option value="crag">crag</option>
            <option value="self_rag">self_rag</option>
            <option value="graph_rag">graph_rag</option>
            <option value="agentic">agentic</option>
          </select>
          <select value={retrievalMode} onChange={(e) => setRetrievalMode(e.target.value)} className="input-field py-1 w-28">
            <option value="hybrid">hybrid</option>
            <option value="dense">dense</option>
            <option value="sparse">sparse</option>
          </select>
          <select value={fusion} onChange={(e) => setFusion(e.target.value)} className="input-field py-1 w-28">
            <option value="rrf">RRF</option>
            <option value="weighted">Weighted</option>
          </select>
          <select value={backend} onChange={(e) => setBackend(e.target.value)} className="input-field py-1 w-28 font-mono">
            <option value="qdrant">qdrant</option>
            <option value="pgvector">pgvector</option>
          </select>
          <label className="flex items-center gap-1.5 text-muted"><input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} /> Rerank</label>
          <label className="flex items-center gap-1.5 text-muted"><input type="checkbox" checked={hyde} onChange={(e) => setHyde(e.target.checked)} /> HyDE</label>
        </div>
      </form>

      {res && trace && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="panel-card p-4 space-y-2 text-xs">
              <h2 className="font-semibold text-sm">Query Understanding</h2>
              <div><span className="text-muted">Original:</span> {trace.understanding?.original_query}</div>
              <div><span className="text-muted">Rewritten:</span> <span className="text-amber font-mono">{trace.understanding?.rewritten_query}</span></div>
              <div className="flex flex-wrap gap-1.5 pt-1">
                <Badge tone="cobalt">{trace.understanding?.query_type}</Badge>
                <Badge>{trace.acl_allowed_doc_count} ACL-authorized docs</Badge>
                <Badge tone="amber">{res.context_tokens}/{res.context_budget} tokens</Badge>
              </div>
              {trace.understanding?.expanded_terms?.length > 0 && (
                <div className="text-muted">Expanded: <span className="font-mono text-ink/90">{trace.understanding.expanded_terms.join(", ")}</span></div>
              )}
            </div>

            <div className="panel-card p-4 space-y-2 text-xs">
              <div className="flex justify-between">
                <h2 className="font-semibold text-sm">Latency Waterfall</h2>
                <span className="font-mono text-amber">{res.latency_ms?.rag_total_ms?.toFixed(1)} ms total</span>
              </div>
              <div className="space-y-1.5">
                {latencies.map(([stage, ms]) => (
                  <div key={stage} className="flex items-center gap-2 font-mono text-[11px]">
                    <span className="w-40 truncate text-muted">{stage}</span>
                    <div className="flex-1 h-2 bg-canvas rounded overflow-hidden">
                      <div className="h-full bg-cobalt" style={{ width: `${Math.max(3, (Number(ms) / maxLat) * 100)}%` }} />
                    </div>
                    <span className="w-16 text-right text-ink">{Number(ms).toFixed(1)}ms</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="panel-card overflow-hidden">
            <div className="flex flex-wrap border-b border-rule bg-surface/40 px-2 pt-2 gap-1 text-xs">
              {([
                ["reranked", `Selected (${trace.final_hits?.length || 0})`],
                ["dense", `Dense (${trace.dense_hits?.length || 0})`],
                ["sparse", `BM25 (${trace.sparse_hits?.length || 0})`],
                ["fused", `Fused (${trace.fused_hits?.length || 0})`],
                ["context", "Final Context Prompt"],
                ["response", "Generated Answer & Citations"],
              ] as const).map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => setTab(key)}
                  className={`px-3 py-1.5 rounded-t border-b-2 transition-colors ${
                    tab === key ? "border-cobalt text-ink bg-panel font-medium" : "border-transparent text-muted hover:text-ink"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="p-4 max-h-[480px] overflow-y-auto">
              {tab === "context" ? (
                <pre className="whitespace-pre-wrap font-mono text-[11px] text-ink/90 leading-relaxed">{res.prompt_context}</pre>
              ) : tab === "response" ? (
                <MarkdownView content={res.answer} citations={res.citations} />
              ) : (
                <div className="space-y-2">
                  {(
                    tab === "reranked"
                      ? trace.final_hits
                      : tab === "dense"
                        ? trace.dense_hits
                        : tab === "sparse"
                          ? trace.sparse_hits
                          : trace.fused_hits
                  || []).map((h: any, idx: number) => (
                    <div key={h.chunk_id + idx} className="p-3 rounded bg-canvas border border-rule text-xs space-y-1">
                      <div className="flex flex-wrap justify-between font-mono text-[11px]">
                        <span className="text-ink font-medium">#{idx + 1} {h.document_title || h.filename} (p.{h.page_number})</span>
                        <span className="text-amber">
                          {h.dense_score !== undefined ? `dense=${h.dense_score.toFixed(3)} ` : ""}
                          {h.sparse_score !== undefined ? `bm25=${h.sparse_score.toFixed(2)} ` : ""}
                          {h.fusion_score !== undefined ? `fusion=${h.fusion_score.toFixed(4)} ` : ""}
                          {h.rerank_score !== undefined ? `rr_logit=${h.rerank_score.toFixed(2)}` : ""}
                        </span>
                      </div>
                      <p className="text-muted whitespace-pre-wrap">{h.content}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
