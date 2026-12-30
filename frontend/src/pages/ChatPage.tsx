import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Plus, Send, ShieldAlert, ThumbsDown, ThumbsUp } from "lucide-react";
import { apiRequest, streamChat } from "../services/apiClient";
import type { CitationItem, RetrievalHit } from "../types/api";
import { MarkdownView } from "../components/MarkdownView";
import { Badge, PageHeader } from "../components/UI";

interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: CitationItem[];
  conflicts?: any[];
  followUps?: string[];
  retrievalHits?: RetrievalHit[];
  latencyMs?: Record<string, number>;
  provider?: string;
  insufficient?: boolean;
  injectionFlagged?: boolean;
  verification?: any;
  feedback?: number;
}

export function ChatPage() {
  const [conversations, setConversations] = useState<any[]>([]);
  const [convId, setConvId] = useState<string | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("baseline");
  const [backend, setBackend] = useState("qdrant");
  const [streaming, setStreaming] = useState(false);
  const [activeCit, setActiveCit] = useState<CitationItem | null>(null);
  const [showEvidence, setShowEvidence] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  const loadConversations = () => {
    apiRequest("/api/v1/conversations?limit=30").then((res) => setConversations(res.items || []));
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, streaming]);

  const openConversation = async (id: string) => {
    setConvId(id);
    setActiveCit(null);
    const detail = await apiRequest(`/api/v1/conversations/${id}`);
    setTurns(
      (detail.messages || []).map((m: any) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        citations: m.citations || [],
        conflicts: m.structured_json?.conflicts || [],
        followUps: m.structured_json?.follow_up_questions || [],
        retrievalHits: m.retrieval_trace?.final_hits || [],
        latencyMs: m.retrieval_trace?.latency_ms || {},
        provider: m.provider_used,
        insufficient: m.insufficient_evidence,
        injectionFlagged: m.injection_flagged,
        verification: m.structured_json?.verification,
      }))
    );
  };

  const startNew = () => {
    setConvId(null);
    setTurns([]);
    setActiveCit(null);
  };

  const sendQuery = async (textOverride?: string) => {
    const q = (textOverride ?? query).trim();
    if (!q || streaming) return;
    setQuery("");
    setStreaming(true);
    const userTurnId = `u-${Date.now()}`;
    const asstTempId = `a-${Date.now()}`;
    setTurns((prev) => [
      ...prev,
      { id: userTurnId, role: "user", content: q },
      { id: asstTempId, role: "assistant", content: "", citations: [], retrievalHits: [] },
    ]);

    let finalMsgId = asstTempId;
    await streamChat(
      {
        query: q,
        conversation_id: convId || undefined,
        orchestration_mode: mode,
        vector_backend: backend,
        rerank: true,
      },
      {
        onTrace: (data) => {
          if (data.conversation_id) setConvId(data.conversation_id);
          if (data.message_id) finalMsgId = data.message_id;
          setTurns((prev) =>
            prev.map((t) =>
              t.id === asstTempId
                ? {
                    ...t,
                    conflicts: data.conflicts || [],
                    retrievalHits: data.retrieval_trace?.final_hits || [],
                    latencyMs: data.retrieval_trace?.latency_ms || {},
                  }
                : t
            )
          );
        },
        onToken: (text) => {
          setTurns((prev) =>
            prev.map((t) => (t.id === asstTempId ? { ...t, content: t.content + text } : t))
          );
        },
        onCitations: (data) => {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === asstTempId
                ? { ...t, citations: data.citations || [], verification: data.verification }
                : t
            )
          );
          if (data.citations?.length) setActiveCit(data.citations[0]);
        },
        onDone: (data) => {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === asstTempId
                ? {
                    ...t,
                    id: finalMsgId,
                    provider: data.provider,
                    followUps: data.follow_up_questions || [],
                    insufficient: data.insufficient_evidence,
                    injectionFlagged: data.injection_flagged,
                    latencyMs: data.latency_ms || t.latencyMs,
                  }
                : t
            )
          );
          setStreaming(false);
          loadConversations();
        },
        onError: (err) => {
          setTurns((prev) =>
            prev.map((t) =>
              t.id === asstTempId ? { ...t, content: `Error: ${err.message}` } : t
            )
          );
          setStreaming(false);
        },
      }
    );
  };

  const sendFeedback = async (msgId: string, rating: number) => {
    try {
      await apiRequest(`/api/v1/chat/messages/${msgId}/feedback`, {
        method: "POST",
        body: JSON.stringify({ rating, reason: rating > 0 ? "helpful" : "inaccurate" }),
      });
      setTurns((prev) => prev.map((t) => (t.id === msgId ? { ...t, feedback: rating } : t)));
    } catch {
      // ignore if temporary id
    }
  };

  const latestHits = [...turns].reverse().find((t) => t.role === "assistant" && t.retrievalHits?.length)?.retrievalHits || [];

  return (
    <div className="flex flex-col h-[calc(100vh-5.5rem)]">
      <PageHeader
        title="Grounded AI Chat"
        subtitle="Answers strictly synthesized from authorized evidence with verifiable citations."
        actions={
          <div className="flex items-center gap-2">
            <select value={mode} onChange={(e) => setMode(e.target.value)} className="input-field py-1.5 text-xs w-32">
              <option value="baseline">Baseline RAG</option>
              <option value="crag">CRAG</option>
              <option value="self_rag">Self-RAG</option>
              <option value="graph_rag">Graph RAG</option>
              <option value="agentic">Agentic RAG</option>
            </select>
            <select value={backend} onChange={(e) => setBackend(e.target.value)} className="input-field py-1.5 text-xs w-28 font-mono">
              <option value="qdrant">Qdrant</option>
              <option value="pgvector">pgvector</option>
            </select>
            <button onClick={() => setShowEvidence((v) => !v)} className="btn-secondary text-xs py-1.5">
              {showEvidence ? "Hide evidence" : "Show evidence"}
            </button>
          </div>
        }
      />

      <div className="flex-1 flex gap-4 min-h-0">
        {/* Conversation Sidebar */}
        <div className="hidden md:flex flex-col w-56 shrink-0 panel-card overflow-hidden">
          <div className="p-2.5 border-b border-rule">
            <button onClick={startNew} className="btn-secondary w-full text-xs py-1.5">
              <Plus className="w-3.5 h-3.5" /> New conversation
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => openConversation(c.id)}
                className={`w-full text-left px-2.5 py-2 rounded text-xs transition-colors ${
                  convId === c.id ? "bg-cobalt/15 text-blue-300 border border-cobalt/30" : "text-muted hover:bg-surface hover:text-ink"
                }`}
              >
                <div className="truncate font-medium">{c.title}</div>
                <div className="text-[10px] font-mono opacity-75 mt-0.5">{c.message_count} msgs · {c.orchestration_mode}</div>
              </button>
            ))}
          </div>
        </div>

        {/* Main Chat Stream */}
        <div className="flex-1 flex flex-col panel-card min-w-0 overflow-hidden">
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {turns.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center px-4">
                <p className="text-sm font-medium text-ink">Query your enterprise knowledge base</p>
                <p className="text-xs text-muted mt-1 max-w-md">
                  Pre-retrieval ACL filters apply before any vector, BM25, or Knowledge Graph search.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {[
                    "What is the standard application log retention period across policy documents?",
                    "How do we remediate error code ERR-4012 in AuthGateway?",
                    "What is the target RTO and RPO for Tier-1 services?",
                  ].map((sample) => (
                    <button
                      key={sample}
                      onClick={() => sendQuery(sample)}
                      className="text-xs px-3 py-1.5 rounded-md bg-surface border border-rule text-ink/90 hover:border-cobalt/50 transition-colors"
                    >
                      {sample}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {turns.map((t) => (
              <div key={t.id} className={t.role === "user" ? "flex justify-end" : "flex justify-start"}>
                {t.role === "user" ? (
                  <div className="max-w-[80%] rounded-lg bg-cobalt/20 border border-cobalt/35 px-3.5 py-2 text-sm text-ink">
                    {t.content}
                  </div>
                ) : (
                  <div className="w-full max-w-[95%] rounded-lg bg-canvas border border-rule p-4 space-y-3">
                    {t.injectionFlagged && (
                      <div className="flex items-center gap-2 px-2.5 py-1.5 rounded bg-crimson/10 border border-crimson/30 text-xs text-crimson">
                        <ShieldAlert className="w-4 h-4 shrink-0" />
                        <span>Prompt-injection attempt detected inside retrieved text and neutralized.</span>
                      </div>
                    )}
                    {t.conflicts && t.conflicts.length > 0 && (
                      <div className="flex items-center gap-2 px-2.5 py-1.5 rounded bg-amber/10 border border-amber/30 text-xs text-amber">
                        <AlertTriangle className="w-4 h-4 shrink-0" />
                        <span>{t.conflicts.length} cross-document conflict(s) identified below.</span>
                      </div>
                    )}

                    <MarkdownView
                      content={t.content || (streaming ? "Retrieving authorized evidence..." : "")}
                      citations={t.citations}
                      onSelectCitation={(c) => {
                        setActiveCit(c);
                        setShowEvidence(true);
                      }}
                    />

                    {t.citations && t.citations.length > 0 && (
                      <div className="pt-2 border-t border-rule flex flex-wrap gap-1.5">
                        {t.citations.map((c) => (
                          <button
                            key={c.id || c.marker}
                            onClick={() => {
                              setActiveCit(c);
                              setShowEvidence(true);
                            }}
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono border transition-colors ${
                              activeCit?.marker === c.marker
                                ? "bg-amber/25 border-amber text-amber"
                                : "bg-surface border-rule text-muted hover:text-amber hover:border-amber/40"
                            }`}
                          >
                            <span className="text-amber">{c.marker}</span>
                            <span className="truncate max-w-[160px]">{c.document_title}</span>
                            <span>p.{c.page_number}</span>
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-rule/60 text-[11px] font-mono text-muted">
                      <div className="flex items-center gap-3">
                        {t.provider && <span>provider: {t.provider}</span>}
                        {t.latencyMs?.rag_total_ms !== undefined && <span>{t.latencyMs.rag_total_ms.toFixed(0)} ms</span>}
                        {t.verification && (
                          <span className={t.verification.all_verified ? "text-emerald" : "text-amber"}>
                            {t.verification.verified_count}/{t.verification.total_referenced_markers} verified
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => sendFeedback(t.id, 1)}
                          className={`p-1 rounded hover:bg-surface ${t.feedback === 1 ? "text-emerald" : ""}`}
                          title="Helpful"
                        >
                          <ThumbsUp className="w-3.5 h-3.5" />
                        </button>
                        <button
                          onClick={() => sendFeedback(t.id, -1)}
                          className={`p-1 rounded hover:bg-surface ${t.feedback === -1 ? "text-crimson" : ""}`}
                          title="Not helpful"
                        >
                          <ThumbsDown className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    {t.followUps && t.followUps.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {t.followUps.map((fu) => (
                          <button
                            key={fu}
                            onClick={() => sendQuery(fu)}
                            className="text-[11px] px-2 py-1 rounded bg-surface border border-rule text-muted hover:text-ink hover:border-cobalt/40"
                          >
                            {fu}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery();
            }}
            className="p-3 border-t border-rule flex gap-2 bg-panel"
          >
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              disabled={streaming}
              placeholder="Ask a question across your authorized documents..."
              className="input-field"
            />
            <button type="submit" disabled={streaming || !query.trim()} className="btn-primary shrink-0">
              <Send className="w-4 h-4" /> Send
            </button>
          </form>
        </div>

        {/* Collapsible Retrieved Evidence & Citation Inspector */}
        {showEvidence && (
          <div className="hidden xl:flex flex-col w-80 shrink-0 panel-card overflow-hidden">
            <div className="px-3.5 py-2.5 border-b border-rule flex items-center justify-between">
              <span className="text-xs font-semibold">Evidence Inspector</span>
              {activeCit && <Badge tone="amber">{activeCit.marker}</Badge>}
            </div>
            <div className="flex-1 overflow-y-auto p-3 space-y-3 text-xs">
              {activeCit ? (
                <div className="p-3 rounded bg-canvas border border-amber/40 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-amber">{activeCit.document_title}</span>
                    <Badge tone={activeCit.verified ? "emerald" : "amber"}>
                      {activeCit.verified ? "verified" : "weak"}
                    </Badge>
                  </div>
                  <div className="font-mono text-[11px] text-muted">
                    {activeCit.filename} · p.{activeCit.page_number} · score {activeCit.relevance_score.toFixed(3)}
                  </div>
                  <div className="text-ink/90 whitespace-pre-wrap leading-relaxed border-l-2 border-amber pl-2.5">
                    {activeCit.quote_excerpt}
                  </div>
                  <div className="flex gap-3 pt-1">
                    {activeCit.id && (
                      <Link to={`/citations/${activeCit.id}`} className="text-blue-400 hover:underline">
                        Open citation view
                      </Link>
                    )}
                    {activeCit.document_id && (
                      <Link to={`/documents/${activeCit.document_id}`} className="text-blue-400 hover:underline">
                        Open document
                      </Link>
                    )}
                  </div>
                </div>
              ) : (
                <p className="text-muted text-center py-6">
                  Click any amber citation pill (e.g. [S1]) to inspect source offsets and verification status.
                </p>
              )}

              {latestHits.length > 0 && (
                <div>
                  <div className="text-[11px] font-semibold text-muted mb-2">
                    Retrieved Chunks ({latestHits.length})
                  </div>
                  <div className="space-y-2">
                    {latestHits.slice(0, 6).map((h, i) => (
                      <div key={h.chunk_id} className="p-2.5 rounded bg-canvas border border-rule space-y-1">
                        <div className="flex justify-between font-mono text-[10px] text-muted">
                          <span className="text-ink/90 truncate max-w-[160px]">
                            #{i + 1} {h.document_title || h.filename}
                          </span>
                          <span>
                            {h.rerank_prob !== undefined ? `rr:${h.rerank_prob.toFixed(2)}` : h.fusion_score?.toFixed(3)}
                          </span>
                        </div>
                        <p className="text-[11px] text-muted line-clamp-3">{h.content}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
