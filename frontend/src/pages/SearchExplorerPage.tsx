import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { RetrievalHit } from "../types/api";
import { Badge, PageHeader } from "../components/UI";

export function SearchExplorerPage() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("hybrid");
  const [fusion, setFusion] = useState("rrf");
  const [backend, setBackend] = useState("qdrant");
  const [rerank, setRerank] = useState(true);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    try {
      const data = await apiRequest("/api/v1/search", {
        method: "POST",
        body: JSON.stringify({
          query,
          mode,
          fusion_method: fusion,
          vector_backend: backend,
          rerank,
          top_n: 12,
        }),
      });
      setRes(data);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Search Explorer"
        subtitle="Test Dense (Qdrant or pgvector), Sparse (BM25), Hybrid Fusion, and Cross-Encoder Reranking."
      />

      <form onSubmit={runSearch} className="panel-card p-4 mb-4 space-y-3">
        <div className="flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search technical codes (ERR-4012), policies, SLAs, or semantic concepts..."
            className="input-field"
          />
          <button type="submit" disabled={busy} className="btn-primary shrink-0">
            <Search className="w-4 h-4" /> {busy ? "Searching..." : "Search"}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-1.5 text-muted">
            Mode
            <select value={mode} onChange={(e) => setMode(e.target.value)} className="input-field py-1 w-28">
              <option value="hybrid">Hybrid</option>
              <option value="dense">Dense</option>
              <option value="sparse">Sparse BM25</option>
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-muted">
            Fusion
            <select value={fusion} onChange={(e) => setFusion(e.target.value)} className="input-field py-1 w-28">
              <option value="rrf">RRF</option>
              <option value="weighted">Weighted</option>
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-muted">
            Vector DB
            <select value={backend} onChange={(e) => setBackend(e.target.value)} className="input-field py-1 w-28 font-mono">
              <option value="qdrant">qdrant</option>
              <option value="pgvector">pgvector</option>
            </select>
          </label>
          <label className="flex items-center gap-1.5 text-muted cursor-pointer">
            <input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} />
            Cross-Encoder Rerank
          </label>
        </div>
      </form>

      {res && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2 text-xs font-mono">
            <Badge tone="cobalt">type: {res.understanding?.query_type}</Badge>
            <Badge tone="emerald">{res.final_hits?.length || 0} results</Badge>
            <Badge>{res.vector_backend}</Badge>
            <Badge>{res.fusion_method}</Badge>
            <Badge tone="amber">{res.latency_ms?.total_ms?.toFixed(1)} ms</Badge>
            {res.cache_hit && <Badge tone="emerald">CACHE HIT</Badge>}
          </div>

          {(res.final_hits || []).map((h: RetrievalHit, idx: number) => (
            <div key={h.chunk_id} className="panel-card p-4 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm">
                  <span className="font-mono text-xs text-muted">#{idx + 1}</span>
                  <Link to={`/documents/${h.document_id}`} className="font-semibold text-ink hover:text-blue-400">
                    {h.document_title || h.filename}
                  </Link>
                  <span className="font-mono text-xs text-muted">p.{h.page_number}</span>
                  {h.section_title && <span className="text-xs text-amber">{h.section_title}</span>}
                </div>
                <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                  {h.dense_score !== undefined && <Badge tone="cobalt">dense {h.dense_score.toFixed(3)}</Badge>}
                  {h.sparse_score !== undefined && <Badge>bm25 {h.sparse_score.toFixed(2)}</Badge>}
                  {h.fusion_score !== undefined && <Badge>fusion {h.fusion_score.toFixed(4)}</Badge>}
                  {h.rerank_prob !== undefined && <Badge tone="amber">rerank {h.rerank_prob.toFixed(3)}</Badge>}
                </div>
              </div>
              <p className="text-xs text-ink/90 whitespace-pre-wrap leading-relaxed">{h.content}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
