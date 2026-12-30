import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { FileText, Sparkles } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { Badge, formatBytes, LoadingSpinner, PageHeader, StatusBadge } from "../components/UI";

export function DocumentViewerPage() {
  const { id } = useParams();
  const [doc, setDoc] = useState<any>(null);
  const [chunks, setChunks] = useState<any[]>([]);
  const [summary, setSummary] = useState<any>(null);
  const [replaceFile, setReplaceFile] = useState<File | null>(null);
  const [msg, setMsg] = useState("");

  const load = () => {
    if (!id) return;
    Promise.all([
      apiRequest(`/api/v1/documents/${id}`),
      apiRequest(`/api/v1/documents/${id}/chunks`),
    ]).then(([d, c]) => {
      setDoc(d);
      setChunks(c.items || []);
    });
  };

  useEffect(() => {
    load();
  }, [id]);

  const handleSummarize = async () => {
    if (!id) return;
    const res = await apiRequest(`/api/v1/documents/${id}/summarize`, { method: "POST" });
    setSummary(res);
  };

  const handleReplace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !replaceFile) return;
    const fd = new FormData();
    fd.append("file", replaceFile);
    await apiRequest(`/api/v1/documents/${id}/replace`, { method: "POST", body: fd });
    setReplaceFile(null);
    setMsg("New document version indexed; prior vectors replaced.");
    load();
  };

  if (!doc) return <LoadingSpinner label="Loading document viewer..." />;

  return (
    <div>
      <PageHeader
        title={doc.title}
        subtitle={`${doc.original_filename} · v${doc.current_version_number} · ${formatBytes(doc.file_size_bytes)}`}
        actions={
          <button onClick={handleSummarize} className="btn-secondary">
            <Sparkles className="w-4 h-4 text-amber" /> Summarize
          </button>
        }
      />

      {msg && <div className="mb-3 p-2.5 rounded border border-emerald/40 bg-emerald/10 text-xs text-emerald">{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="space-y-4">
          <div className="panel-card p-4 space-y-2 text-xs">
            <h2 className="font-semibold text-sm mb-2">Metadata & Governance</h2>
            <div className="flex justify-between"><span className="text-muted">Status</span><StatusBadge status={doc.status} /></div>
            <div className="flex justify-between"><span className="text-muted">ACL Visibility</span><StatusBadge status={doc.acl_visibility} /></div>
            <div className="flex justify-between"><span className="text-muted">Category</span><Badge>{doc.category}</Badge></div>
            <div className="flex justify-between"><span className="text-muted">Pages / Chunks</span><span className="font-mono">{doc.page_count} / {doc.chunk_count}</span></div>
            <div className="flex justify-between"><span className="text-muted">SHA-256</span><span className="font-mono text-[11px]">{doc.sha256_hash.slice(0, 14)}…</span></div>
            <div className="pt-2 flex flex-wrap gap-1">
              {(doc.tags || []).map((t: string) => <Badge key={t} tone="cobalt">{t}</Badge>)}
            </div>
          </div>

          <div className="panel-card p-4 space-y-2 text-xs">
            <h2 className="font-semibold text-sm mb-1">Version History ({doc.versions?.length || 0})</h2>
            {(doc.versions || []).map((v: any) => (
              <div key={v.id} className="p-2 rounded bg-canvas border border-rule flex justify-between font-mono text-[11px]">
                <span>v{v.version_number} · {v.chunking_strategy}</span>
                <StatusBadge status={v.is_current ? "active" : "superseded"} />
              </div>
            ))}
            <form onSubmit={handleReplace} className="pt-2 border-t border-rule space-y-2">
              <div className="text-[11px] text-muted">Upload replacement version</div>
              <input type="file" onChange={(e) => setReplaceFile(e.target.files?.[0] || null)} className="text-[11px] text-muted w-full" />
              <button type="submit" disabled={!replaceFile} className="btn-secondary w-full text-xs py-1">
                Replace document
              </button>
            </form>
          </div>
        </div>

        <div className="lg:col-span-2 space-y-4">
          {summary && (
            <div className="panel-card p-4 border-amber/40">
              <h2 className="text-sm font-semibold text-amber mb-2">Section-Level Summary ({summary.provider})</h2>
              <div className="space-y-1.5 text-xs text-ink/90">
                {(summary.sections || []).map((s: any, i: number) => (
                  <div key={i} className="p-2 rounded bg-canvas border border-rule">
                    <div className="font-medium text-ink">{s.section}</div>
                    <p className="text-muted mt-0.5">{s.summary}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="panel-card p-4">
            <h2 className="text-sm font-semibold mb-3 flex items-center gap-2">
              <FileText className="w-4 h-4 text-cobalt" /> Indexed Chunks ({chunks.length})
            </h2>
            <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
              {chunks.map((c) => (
                <div key={c.id} className="p-3 rounded bg-canvas border border-rule text-xs">
                  <div className="flex justify-between font-mono text-[11px] text-muted mb-1">
                    <span>
                      #{c.chunk_index} · {c.chunk_type}{c.is_parent ? " (PARENT)" : ""} · p.{c.page_number}
                    </span>
                    <span>
                      {c.token_count} tok · [{c.char_start}:{c.char_end}]
                    </span>
                  </div>
                  {c.section_title && <div className="text-amber text-[11px] mb-1">{c.section_title}</div>}
                  <p className="whitespace-pre-wrap text-ink/90 leading-relaxed">{c.content}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function CitationViewerPage() {
  const { id } = useParams();
  const [cit, setCit] = useState<any>(null);

  useEffect(() => {
    if (id) apiRequest(`/api/v1/chat/citations/${id}`).then(setCit);
  }, [id]);

  if (!cit) return <LoadingSpinner label="Verifying citation..." />;

  return (
    <div>
      <PageHeader
        title={`Citation Verification · ${cit.marker}`}
        subtitle={`${cit.document_title} (${cit.filename}, p.${cit.page_number})`}
        actions={
          cit.document_id ? (
            <Link to={`/documents/${cit.document_id}`} className="btn-secondary">
              Open source document
            </Link>
          ) : null
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="panel-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Verification Result</h2>
            <Badge tone={cit.verified ? "emerald" : "amber"}>{cit.verification_note}</Badge>
          </div>
          <div className="text-xs font-mono text-muted space-y-1">
            <div>Section: {cit.section_title || "Body"}</div>
            <div>Character offsets: [{cit.char_start} : {cit.char_end}]</div>
            <div>Relevance score: {cit.relevance_score?.toFixed(4)}</div>
          </div>
          <div className="pt-3 border-t border-rule">
            <div className="text-xs text-muted mb-1">Generated Answer Context</div>
            <pre className="whitespace-pre-wrap font-sans text-xs text-ink/90 bg-canvas border border-rule p-3 rounded">
              {cit.answer_context}
            </pre>
          </div>
        </div>

        <div className="panel-card p-5 space-y-2 border-amber/40">
          <h2 className="text-sm font-semibold text-amber">Exact Retrieved Source Chunk</h2>
          <pre className="whitespace-pre-wrap font-sans text-xs text-ink leading-relaxed bg-canvas border border-rule p-3 rounded max-h-[500px] overflow-y-auto">
            {cit.full_chunk_content}
          </pre>
        </div>
      </div>
    </div>
  );
}
