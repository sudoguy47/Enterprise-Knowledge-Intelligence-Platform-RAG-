import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { Badge, LoadingSpinner, PageHeader, StatCard } from "../components/UI";

export function KnowledgeBasePage() {
  const [graph, setGraph] = useState<any>(null);
  const [query, setQuery] = useState("");
  const [selectedEntity, setSelectedEntity] = useState<any>(null);

  const loadGraph = (q?: string) => {
    const url = q ? `/api/v1/retrieval/graph?query=${encodeURIComponent(q)}` : "/api/v1/retrieval/graph";
    apiRequest(url).then((res) => {
      if (q) {
        setGraph({
          nodes: res.entities || [],
          edges: (res.relationships || []).map((r: any) => ({
            ...r,
            source_name: r.source,
            target_name: r.target,
          })),
          stats: {
            entity_count: (res.entities || []).length,
            relationship_count: (res.relationships || []).length,
          },
        });
      } else {
        setGraph(res);
      }
    });
  };

  useEffect(() => {
    loadGraph();
  }, []);

  if (!graph) return <LoadingSpinner label="Loading knowledge graph..." />;

  const nodes = graph.nodes || [];
  const edges = graph.edges || [];

  const typeTone = (t: string): "cobalt" | "amber" | "emerald" | "neutral" => {
    if (t === "STANDARD" || t === "PROTOCOL") return "amber";
    if (t === "SYSTEM") return "cobalt";
    if (t === "METRIC" || t === "CODE") return "emerald";
    return "neutral";
  };

  return (
    <div>
      <PageHeader
        title="Knowledge Graph Explorer"
        subtitle="ACL-filtered entity extraction, alias resolution, and multi-hop relationships."
      />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-4">
        <StatCard label="Canonical Entities" value={graph.stats?.entity_count ?? nodes.length} accent="cobalt" />
        <StatCard label="Relationships" value={graph.stats?.relationship_count ?? edges.length} accent="amber" />
        <StatCard
          label="Entity Types"
          value={new Set(nodes.map((n: any) => n.entity_type)).size}
        />
        <StatCard
          label="Relation Types"
          value={new Set(edges.map((e: any) => e.relation_type)).size}
        />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadGraph(query.trim() || undefined);
        }}
        className="flex gap-2 mb-4"
      >
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Traverse multi-hop graph around an entity (e.g. AuthGateway, ISO-27001, KeyVaultService)..."
          className="input-field"
        />
        <button type="submit" className="btn-primary shrink-0">
          <Search className="w-4 h-4" /> Traverse
        </button>
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              loadGraph();
            }}
            className="btn-secondary shrink-0"
          >
            Reset
          </button>
        )}
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="panel-card p-4">
          <h2 className="text-sm font-semibold mb-3">Extracted Entities ({nodes.length})</h2>
          <div className="space-y-1.5 max-h-[460px] overflow-y-auto pr-1">
            {nodes.map((n: any) => (
              <button
                key={n.id}
                onClick={() => setSelectedEntity(n)}
                className={`w-full text-left px-2.5 py-2 rounded border text-xs flex items-center justify-between transition-colors ${
                  selectedEntity?.id === n.id
                    ? "bg-cobalt/15 border-cobalt/40 text-ink"
                    : "bg-canvas border-rule hover:bg-surface text-ink/90"
                }`}
              >
                <span className="font-medium truncate">{n.name}</span>
                <Badge tone={typeTone(n.entity_type)}>{n.entity_type}</Badge>
              </button>
            ))}
          </div>
        </div>

        <div className="panel-card p-4 lg:col-span-2">
          <h2 className="text-sm font-semibold mb-3">Relationship Triples ({edges.length})</h2>
          <div className="space-y-2 max-h-[460px] overflow-y-auto pr-1">
            {edges
              .filter(
                (e: any) =>
                  !selectedEntity ||
                  e.source_name === selectedEntity.name ||
                  e.target_name === selectedEntity.name
              )
              .map((e: any) => (
                <div key={e.id} className="p-2.5 rounded bg-canvas border border-rule text-xs">
                  <div className="flex flex-wrap items-center gap-2 font-mono">
                    <span className="text-blue-300 font-medium">{e.source_name}</span>
                    <span className="px-1.5 py-0.5 rounded bg-amber/15 text-amber border border-amber/30 text-[10px]">
                      {e.relation_type}
                    </span>
                    <span className="text-emerald font-medium">{e.target_name}</span>
                  </div>
                  {e.evidence_text && (
                    <p className="mt-1.5 text-muted leading-relaxed">{e.evidence_text}</p>
                  )}
                </div>
              ))}
          </div>
        </div>
      </div>
    </div>
  );
}
