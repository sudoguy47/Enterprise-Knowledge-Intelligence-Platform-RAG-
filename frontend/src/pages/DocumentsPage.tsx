import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, RefreshCw, Search, Trash2, Upload } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import type { DocumentItem } from "../types/api";
import { Badge, EmptyState, formatBytes, LoadingSpinner, PageHeader, StatusBadge } from "../components/UI";

export function DocumentLibraryPage() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [extension, setExtension] = useState("");
  const [msg, setMsg] = useState("");

  const loadDocs = () => {
    setLoading(true);
    const params = new URLSearchParams();
    if (search.trim()) params.set("search", search.trim());
    if (category) params.set("category", category);
    if (extension) params.set("extension", extension);
    apiRequest(`/api/v1/documents?${params.toString()}`)
      .then((res) => {
        setDocs(res.items || []);
        setTotal(res.total || 0);
      })
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDocs();
  }, [category, extension]);

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Delete "${title}" and purge all vectors from Qdrant and pgvector?`)) return;
    try {
      await apiRequest(`/api/v1/documents/${id}`, { method: "DELETE" });
      setMsg(`Deleted "${title}" and purged indexes.`);
      loadDocs();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const handleReindex = async (id: string) => {
    try {
      await apiRequest(`/api/v1/documents/${id}/reindex`, { method: "POST" });
      setMsg("Re-indexing completed across Qdrant, pgvector, BM25, and Knowledge Graph.");
      loadDocs();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <div>
      <PageHeader
        title="Document Library"
        subtitle={`${total} authorized document(s) in active workspace`}
        actions={
          <Link to="/documents/upload" className="btn-primary">
            <Upload className="w-4 h-4" /> Upload document
          </Link>
        }
      />

      {msg && (
        <div className="mb-3 px-3 py-2 rounded border border-cobalt/30 bg-cobalt/10 text-xs text-blue-300 flex justify-between">
          <span>{msg}</span>
          <button onClick={() => setMsg("")} className="text-muted hover:text-ink">Dismiss</button>
        </div>
      )}

      <div className="panel-card p-3 mb-4 flex flex-wrap items-center gap-2">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadDocs();
          }}
          className="flex gap-2 flex-1 min-w-[220px]"
        >
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title or filename..."
            className="input-field"
          />
          <button type="submit" className="btn-secondary">
            <Search className="w-4 h-4" />
          </button>
        </form>
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-field w-44">
          <option value="">All categories</option>
          <option value="security_policy">Security policy</option>
          <option value="compliance">Compliance</option>
          <option value="runbook">Runbook</option>
          <option value="architecture">Architecture</option>
          <option value="finance">Finance</option>
          <option value="legal_contract">Legal contract</option>
          <option value="product_spec">Product spec</option>
        </select>
        <select value={extension} onChange={(e) => setExtension(e.target.value)} className="input-field w-32">
          <option value="">All types</option>
          {["pdf", "docx", "doc", "txt", "md", "html", "csv", "xlsx", "pptx", "json", "xml"].map((ext) => (
            <option key={ext} value={ext}>.{ext}</option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingSpinner />
      ) : docs.length === 0 ? (
        <EmptyState
          title="No documents match your filter"
          description="Upload PDF, DOCX, DOC, TXT, Markdown, HTML, CSV, XLSX, PPTX, JSON, or XML files to build your knowledge base."
          action={<Link to="/documents/upload" className="btn-primary">Upload first document</Link>}
        />
      ) : (
        <div className="panel-card overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-muted border-b border-rule bg-surface/40">
                <th className="py-2.5 px-3 font-medium">Title / Filename</th>
                <th className="py-2.5 px-3 font-medium">Type</th>
                <th className="py-2.5 px-3 font-medium">Category</th>
                <th className="py-2.5 px-3 font-medium">ACL</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-3 font-medium text-right">Chunks</th>
                <th className="py-2.5 px-3 font-medium text-right">Size</th>
                <th className="py-2.5 px-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule/60">
              {docs.map((d) => (
                <tr key={d.id} className="hover:bg-surface/30">
                  <td className="py-2.5 px-3">
                    <Link to={`/documents/${d.id}`} className="font-medium text-ink hover:text-blue-400">
                      {d.title}
                    </Link>
                    <div className="font-mono text-[11px] text-muted">
                      {d.original_filename} · v{d.current_version_number}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 font-mono text-muted">.{d.file_extension}</td>
                  <td className="py-2.5 px-3"><Badge>{d.category}</Badge></td>
                  <td className="py-2.5 px-3"><StatusBadge status={d.acl_visibility} /></td>
                  <td className="py-2.5 px-3"><StatusBadge status={d.status} /></td>
                  <td className="py-2.5 px-3 text-right font-mono">{d.chunk_count}</td>
                  <td className="py-2.5 px-3 text-right font-mono text-muted">{formatBytes(d.file_size_bytes)}</td>
                  <td className="py-2.5 px-3">
                    <div className="flex items-center justify-end gap-1">
                      <Link to={`/documents/${d.id}`} className="p-1.5 rounded hover:bg-surface text-muted hover:text-ink" title="Inspect">
                        <Eye className="w-3.5 h-3.5" />
                      </Link>
                      <button onClick={() => handleReindex(d.id)} className="p-1.5 rounded hover:bg-surface text-muted hover:text-cobalt" title="Re-index">
                        <RefreshCw className="w-3.5 h-3.5" />
                      </button>
                      <button onClick={() => handleDelete(d.id, d.title)} className="p-1.5 rounded hover:bg-surface text-muted hover:text-crimson" title="Delete">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function DocumentUploadPage() {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("general");
  const [tags, setTags] = useState("");
  const [acl, setAcl] = useState("workspace");
  const [strategy, setStrategy] = useState("structure_aware");
  const [chunkSize, setChunkSize] = useState(1000);
  const [chunkOverlap, setChunkOverlap] = useState(160);
  const [dupPolicy, setDupPolicy] = useState("reject");
  const [preview, setPreview] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const runPreview = async () => {
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("chunking_strategy", strategy);
      fd.append("chunk_size", String(chunkSize));
      fd.append("chunk_overlap", String(chunkOverlap));
      const res = await apiRequest("/api/v1/ingestion/preview-chunks", { method: "POST", body: fd });
      setPreview(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const runUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError("");
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      if (title.trim()) fd.append("title", title.trim());
      fd.append("category", category);
      fd.append("tags", tags);
      fd.append("acl_visibility", acl);
      fd.append("chunking_strategy", strategy);
      fd.append("chunk_size", String(chunkSize));
      fd.append("chunk_overlap", String(chunkOverlap));
      fd.append("duplicate_policy", dupPolicy);
      const res = await apiRequest("/api/v1/documents/upload", { method: "POST", body: fd });
      setResult(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Upload & Pre-Index Chunk Preview"
        subtitle="Supports PDF (with OCR), DOCX, DOC, TXT, Markdown, HTML, CSV, XLSX, PPTX, JSON, and XML."
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form onSubmit={runUpload} className="panel-card p-5 space-y-4">
          {error && <div className="p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">{error}</div>}
          {result && (
            <div className="p-3 rounded border border-emerald/40 bg-emerald/10 text-xs text-emerald space-y-1">
              <div className="font-semibold">Ingested: {result.document.title}</div>
              <div className="font-mono">
                Status: {result.ingestion_job?.status} ({result.ingestion_job?.progress_pct}%) · {result.document.chunk_count} chunks · {result.ingestion_job?.total_duration_ms?.toFixed(0)} ms
              </div>
              <Link to={`/documents/${result.document.id}`} className="underline text-blue-300">
                Open Document Viewer
              </Link>
            </div>
          )}

          <div className="border border-dashed border-rule rounded-lg p-5 bg-canvas text-center">
            <input
              type="file"
              accept=".pdf,.docx,.doc,.txt,.md,.html,.csv,.xlsx,.pptx,.json,.xml"
              onChange={(e) => {
                const f = e.target.files?.[0] || null;
                setFile(f);
                setPreview(null);
                setResult(null);
              }}
              className="block w-full text-xs text-muted file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-cobalt file:text-white file:text-xs file:font-medium hover:file:bg-blue-500"
            />
            {file && (
              <div className="mt-2 font-mono text-xs text-ink">
                {file.name} ({formatBytes(file.size)})
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs text-muted mb-1">Display title (optional)</label>
              <input value={title} onChange={(e) => setTitle(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">ACL Visibility</label>
              <select value={acl} onChange={(e) => setAcl(e.target.value)} className="input-field">
                <option value="workspace">Workspace</option>
                <option value="restricted">Restricted (ACL)</option>
                <option value="owner_only">Owner Only</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Category</label>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="input-field">
                <option value="general">Auto-classify</option>
                <option value="security_policy">Security policy</option>
                <option value="compliance">Compliance</option>
                <option value="runbook">Runbook</option>
                <option value="architecture">Architecture</option>
                <option value="finance">Finance</option>
                <option value="legal_contract">Legal contract</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Duplicate Policy</label>
              <select value={dupPolicy} onChange={(e) => setDupPolicy(e.target.value)} className="input-field">
                <option value="reject">Reject duplicates</option>
                <option value="new_version">Create new version</option>
                <option value="skip">Skip existing</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs text-muted mb-1">Tags (comma-separated)</label>
            <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="iso27001, policy, q4" className="input-field" />
          </div>

          <div className="grid grid-cols-3 gap-3 pt-2 border-t border-rule">
            <div>
              <label className="block text-xs text-muted mb-1">Chunking strategy</label>
              <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className="input-field">
                <option value="structure_aware">Structure-aware</option>
                <option value="parent_child">Parent-child</option>
                <option value="recursive_character">Recursive char</option>
                <option value="sentence">Sentence</option>
                <option value="semantic">Semantic</option>
                <option value="fixed_size">Fixed size</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Chunk size</label>
              <input type="number" min={200} max={4000} value={chunkSize} onChange={(e) => setChunkSize(Number(e.target.value))} className="input-field font-mono" />
            </div>
            <div>
              <label className="block text-xs text-muted mb-1">Overlap</label>
              <input type="number" min={0} max={1000} value={chunkOverlap} onChange={(e) => setChunkOverlap(Number(e.target.value))} className="input-field font-mono" />
            </div>
          </div>

          <div className="flex gap-2">
            <button type="button" onClick={runPreview} disabled={!file || busy} className="btn-secondary flex-1">
              Inspect chunks before indexing
            </button>
            <button type="submit" disabled={!file || busy} className="btn-primary flex-1">
              {busy ? "Processing..." : "Upload & ingest"}
            </button>
          </div>
        </form>

        <div className="panel-card p-5">
          <h2 className="text-sm font-semibold mb-2">Pre-Index Chunk Inspector</h2>
          {!preview ? (
            <p className="text-xs text-muted py-12 text-center">
              Select a file and click "Inspect chunks before indexing" to verify parsing, tables, OCR pages, heading hierarchy, and character offsets.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-2 text-xs font-mono">
                <Badge tone="cobalt">{preview.parser}</Badge>
                <Badge>{preview.total_chunks} chunks</Badge>
                <Badge>{preview.tables_found} tables</Badge>
                <Badge>{preview.page_count} page(s)</Badge>
                {preview.ocr_pages?.length > 0 && <Badge tone="amber">OCR p.{preview.ocr_pages.join(",")}</Badge>}
              </div>
              <div className="space-y-2 max-h-[430px] overflow-y-auto pr-1">
                {(preview.chunks || []).map((c: any) => (
                  <div key={c.chunk_key} className="p-2.5 rounded bg-canvas border border-rule text-xs">
                    <div className="flex items-center justify-between font-mono text-[11px] text-muted mb-1">
                      <span>
                        #{c.chunk_index} · {c.chunk_type}{c.is_parent ? " (PARENT)" : ""} · p.{c.page_number}
                      </span>
                      <span>
                        {c.token_count} tok · [{c.char_start}:{c.char_end}]
                      </span>
                    </div>
                    {c.section_title && <div className="text-[11px] text-amber mb-1">{c.section_title}</div>}
                    <pre className="whitespace-pre-wrap font-sans text-xs text-ink/90 line-clamp-4">{c.content}</pre>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
