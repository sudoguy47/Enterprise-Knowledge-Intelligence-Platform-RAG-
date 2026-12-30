import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { FolderPlus, Trash2 } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { Badge, EmptyState, LoadingSpinner, PageHeader } from "../components/UI";

export function CollectionsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [color, setColor] = useState("#3B82F6");

  const load = () => {
    apiRequest("/api/v1/collections").then((r) => setItems(r.items || []));
  };

  useEffect(() => {
    load();
  }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    await apiRequest("/api/v1/collections", {
      method: "POST",
      body: JSON.stringify({ name, description, color }),
    });
    setName("");
    setDescription("");
    load();
  };

  const remove = async (id: string) => {
    await apiRequest(`/api/v1/collections/${id}`, { method: "DELETE" });
    load();
  };

  return (
    <div>
      <PageHeader title="Collections Management" subtitle="Organize workspace documents into logical folders and retrieval scopes." />
      <form onSubmit={create} className="panel-card p-4 mb-4 flex flex-wrap gap-2 items-end">
        <div className="flex-1 min-w-[180px]">
          <label className="block text-xs text-muted mb-1">Collection name</label>
          <input required value={name} onChange={(e) => setName(e.target.value)} className="input-field" placeholder="e.g. Security Policies" />
        </div>
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs text-muted mb-1">Description</label>
          <input value={description} onChange={(e) => setDescription(e.target.value)} className="input-field" placeholder="Optional description" />
        </div>
        <input type="color" value={color} onChange={(e) => setColor(e.target.value)} className="h-9 w-12 rounded bg-canvas border border-rule p-0.5" />
        <button type="submit" className="btn-primary">
          <FolderPlus className="w-4 h-4" /> Create
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        {items.map((c) => (
          <div key={c.id} className="panel-card p-4 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="w-3 h-3 rounded-sm" style={{ backgroundColor: c.color }} />
                  <span className="font-semibold text-sm text-ink">{c.name}</span>
                </div>
                <button onClick={() => remove(c.id)} className="text-muted hover:text-crimson">
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
              <p className="text-xs text-muted mt-1.5">{c.description || "No description"}</p>
            </div>
            <div className="mt-3 pt-2 border-t border-rule flex justify-between items-center text-xs">
              <Badge tone="cobalt">{c.document_count} documents</Badge>
              <Link to="/documents" className="text-blue-400 hover:underline">Browse</Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ConversationsPage() {
  const [items, setItems] = useState<any[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const load = (q?: string) => {
    setLoading(true);
    const url = q ? `/api/v1/conversations?search=${encodeURIComponent(q)}` : "/api/v1/conversations";
    apiRequest(url).then((r) => setItems(r.items || [])).finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const remove = async (id: string) => {
    await apiRequest(`/api/v1/conversations/${id}`, { method: "DELETE" });
    load(search);
  };

  return (
    <div>
      <PageHeader title="Conversation History" subtitle="User- and tenant-isolated chat archive with rolling summaries." />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load(search);
        }}
        className="flex gap-2 mb-4"
      >
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search conversations..." className="input-field" />
        <button type="submit" className="btn-secondary">Search</button>
      </form>

      {loading ? (
        <LoadingSpinner />
      ) : items.length === 0 ? (
        <EmptyState title="No conversations yet" description="Start asking questions in AI Chat to build your private research archive." action={<Link to="/chat" className="btn-primary">Open AI Chat</Link>} />
      ) : (
        <div className="space-y-2">
          {items.map((c) => (
            <div key={c.id} className="panel-card p-4 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <div className="font-medium text-sm text-ink truncate">{c.title}</div>
                <div className="text-xs text-muted mt-0.5 truncate">{c.summary || "No summary"}</div>
                <div className="flex gap-2 mt-1.5 font-mono text-[11px] text-muted">
                  <Badge tone="cobalt">{c.orchestration_mode}</Badge>
                  <span>{c.message_count} messages</span>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Link to="/chat" className="btn-secondary text-xs py-1">Resume</Link>
                <button onClick={() => remove(c.id)} className="p-1.5 text-muted hover:text-crimson"><Trash2 className="w-4 h-4" /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
