import React, { useEffect, useState } from "react";
import { RefreshCw, UserPlus } from "lucide-react";
import { apiRequest } from "../services/apiClient";
import { Badge, LoadingSpinner, PageHeader, StatusBadge } from "../components/UI";

export function UsersAdminPage() {
  const [users, setUsers] = useState<any[]>([]);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("editor");
  const [err, setErr] = useState("");

  const load = () => {
    setErr("");
    apiRequest("/api/v1/users")
      .then((r) => setUsers(r.items || []))
      .catch((e) => setErr(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      await apiRequest("/api/v1/users", {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password, role }),
      });
      setEmail("");
      setFullName("");
      setPassword("");
      load();
    } catch (e: any) {
      setErr(e.message);
    }
  };

  const changeRole = async (uid: string, newRole: string) => {
    await apiRequest(`/api/v1/users/${uid}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role: newRole }),
    });
    load();
  };

  return (
    <div>
      <PageHeader title="User & Role Management" subtitle="Multi-tenant RBAC across Super Admin, Org Admin, Workspace Admin, Editor, and Viewer." />
      {err && <div className="mb-3 p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">{err}</div>}
      <form onSubmit={createUser} className="panel-card p-4 mb-4 grid grid-cols-1 md:grid-cols-5 gap-2">
        <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" className="input-field" />
        <input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Full name" className="input-field" />
        <input required minLength={8} type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password (8+ chars)" className="input-field" />
        <select value={role} onChange={(e) => setRole(e.target.value)} className="input-field">
          <option value="viewer">viewer</option>
          <option value="editor">editor</option>
          <option value="workspace_admin">workspace_admin</option>
          <option value="org_admin">org_admin</option>
        </select>
        <button type="submit" className="btn-primary"><UserPlus className="w-4 h-4" /> Add user</button>
      </form>

      <div className="panel-card overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-muted border-b border-rule bg-surface/40">
              <th className="py-2.5 px-3">User</th>
              <th className="py-2.5 px-3">Email</th>
              <th className="py-2.5 px-3">Role</th>
              <th className="py-2.5 px-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rule/60">
            {users.map((u) => (
              <tr key={u.id}>
                <td className="py-2.5 px-3 font-medium text-ink">{u.full_name}</td>
                <td className="py-2.5 px-3 font-mono text-muted">{u.email}</td>
                <td className="py-2.5 px-3">
                  <select value={u.role} onChange={(e) => changeRole(u.id, e.target.value)} className="input-field py-1 w-40 font-mono text-xs">
                    <option value="viewer">viewer</option>
                    <option value="editor">editor</option>
                    <option value="workspace_admin">workspace_admin</option>
                    <option value="org_admin">org_admin</option>
                  </select>
                </td>
                <td className="py-2.5 px-3"><StatusBadge status={u.is_active ? "active" : "disabled"} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function OrganizationPage() {
  const [org, setOrg] = useState<any>(null);
  const [workspaces, setWorkspaces] = useState<any[]>([]);
  const [mcp, setMcp] = useState<any>(null);

  useEffect(() => {
    Promise.all([
      apiRequest("/api/v1/organizations/current"),
      apiRequest("/api/v1/workspaces"),
      apiRequest("/api/v1/mcp/tools"),
    ]).then(([o, ws, m]) => {
      setOrg(o);
      setWorkspaces(ws.items || []);
      setMcp(m);
    });
  }, []);

  if (!org) return <LoadingSpinner />;

  return (
    <div>
      <PageHeader title="Organization Settings & MCP Server" subtitle="Tenant configuration, workspaces, teams, and Model Context Protocol tool catalog." />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
        <div className="panel-card p-4 space-y-2 text-xs">
          <h2 className="font-semibold text-sm">Organization Profile</h2>
          <div className="flex justify-between"><span className="text-muted">Name</span><span className="text-ink font-medium">{org.name}</span></div>
          <div className="flex justify-between"><span className="text-muted">Slug</span><span className="font-mono text-muted">{org.slug}</span></div>
          <div className="flex justify-between"><span className="text-muted">Teams</span><span className="font-mono">{org.teams?.length || 0}</span></div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <h2 className="font-semibold text-sm">Workspaces ({workspaces.length})</h2>
          {workspaces.map((w) => (
            <div key={w.id} className="p-2 rounded bg-canvas border border-rule flex justify-between items-center">
              <div>
                <div className="font-medium text-ink">{w.name}</div>
                <div className="font-mono text-[10px] text-muted">{w.slug}</div>
              </div>
              {w.is_active && <Badge tone="emerald">active</Badge>}
            </div>
          ))}
        </div>
      </div>

      <div className="panel-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="font-semibold text-sm">MCP JSON-RPC 2.0 Tool Catalog</h2>
            <div className="text-xs font-mono text-muted">Endpoint: POST {mcp?.jsonrpc_endpoint} · Protocol {mcp?.protocol_version}</div>
          </div>
          <Badge tone="cobalt">{mcp?.tools?.length || 0} tools registered</Badge>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
          {(mcp?.tools || []).map((t: any) => (
            <div key={t.name} className="p-3 rounded bg-canvas border border-rule text-xs">
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="font-mono font-semibold text-ink">{t.name}</span>
                <Badge tone={t.readOnly ? "emerald" : "crimson"}>{t.readOnly ? "read-only" : "mutating"}</Badge>
              </div>
              <p className="text-muted">{t.description}</p>
              <div className="mt-1 font-mono text-[10px] text-amber">perm: {t.requiredPermission}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function ModelsConfigPage() {
  const [data, setData] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => {
    apiRequest("/api/v1/models").then(setData);
  };

  useEffect(() => {
    load();
  }, []);

  const migrate = async () => {
    setBusy(true);
    setMsg("");
    try {
      const res = await apiRequest("/api/v1/models/migrate-embeddings", { method: "POST" });
      setMsg(`Controlled migration ${res.status}: ${res.migrated_chunks}/${res.total_chunks} chunks re-embedded into ${res.target_model}.`);
      load();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (!data) return <LoadingSpinner />;

  return (
    <div>
      <PageHeader
        title="Model & Vector Index Configuration"
        subtitle="Honest provider credential status, OCR engine, and controlled re-embedding migration."
        actions={
          <button onClick={migrate} disabled={busy} className="btn-secondary">
            <RefreshCw className="w-4 h-4" /> {busy ? "Re-embedding..." : "Re-embed workspace"}
          </button>
        }
      />

      {msg && <div className="mb-3 p-2.5 rounded border border-cobalt/40 bg-cobalt/10 text-xs text-blue-300">{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mb-4">
        <div className="panel-card p-4 space-y-2 text-xs">
          <h2 className="font-semibold text-sm">Active Runtime Stack</h2>
          <div className="flex justify-between"><span className="text-muted">Embeddings</span><span className="font-mono text-ink">{data.active.embedding_model} ({data.active.embedding_dimension}d)</span></div>
          <div className="flex justify-between"><span className="text-muted">Reranker</span><span className="font-mono text-ink">{data.active.reranker_model}</span></div>
          <div className="flex justify-between"><span className="text-muted">Vector Store Mode</span><Badge tone="cobalt">{data.active.vector_store_mode}</Badge></div>
          <div className="flex justify-between"><span className="text-muted">Default Read Backend</span><span className="font-mono text-emerald">{data.active.vector_store_read_backend}</span></div>
          <div className="flex justify-between"><span className="text-muted">OCR Backend</span><span className="font-mono text-amber">{data.ocr?.active_backend}</span></div>
        </div>

        <div className="panel-card p-4 space-y-2 text-xs">
          <h2 className="font-semibold text-sm">LLM Providers (Live Credential Status)</h2>
          {(data.llm_providers || []).map((p: any) => (
            <div key={p.provider} className="p-2 rounded bg-canvas border border-rule flex items-center justify-between gap-2">
              <div>
                <div className="font-mono font-medium text-ink">{p.provider} · {p.model}</div>
                {p.reason && <div className="text-[10px] text-muted">reason: {p.reason}</div>}
              </div>
              <Badge tone={p.configured ? "emerald" : "neutral"}>
                {p.configured ? "configured" : "unconfigured"}
              </Badge>
            </div>
          ))}
        </div>
      </div>

      <div className="panel-card p-4">
        <h2 className="font-semibold text-sm mb-2">Embedding Migration History</h2>
        {(data.migrations || []).length === 0 ? (
          <p className="text-xs text-muted">No embedding migrations executed yet.</p>
        ) : (
          <div className="space-y-1.5 text-xs font-mono">
            {data.migrations.map((m: any) => (
              <div key={m.id} className="p-2 rounded bg-canvas border border-rule flex justify-between">
                <span>{m.source_model} → {m.target_model} ({m.migrated_chunks}/{m.total_chunks})</span>
                <StatusBadge status={m.status} />
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function MonitoringPage() {
  const [status, setStatus] = useState<any>(null);

  const load = () => {
    apiRequest("/api/v1/admin/system-status").then(setStatus);
  };

  useEffect(() => {
    load();
  }, []);

  if (!status) return <LoadingSpinner />;

  return (
    <div>
      <PageHeader
        title="System Health & Readiness"
        subtitle="Live dependency probes for PostgreSQL, pgvector, Qdrant, Redis, local neural models, and OCR."
        actions={<button onClick={load} className="btn-secondary"><RefreshCw className="w-4 h-4" /> Probe</button>}
      />

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">PostgreSQL 16 + pgvector</span><StatusBadge status={status.database?.status} /></div>
          <div className="font-mono text-muted">pgvector v{status.database?.pgvector_version}</div>
          <div className="font-mono text-muted">indexed vectors: {status.vector_stores?.pgvector?.indexed_vectors}</div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">Qdrant Vector DB</span><StatusBadge status={status.vector_stores?.qdrant?.status} /></div>
          <div className="font-mono text-muted">collection: {status.vector_stores?.qdrant?.collection}</div>
          <div className="font-mono text-muted">points: {status.vector_stores?.qdrant?.points_count ?? 0}</div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">Redis Cache & Broker</span><StatusBadge status={status.redis?.status} /></div>
          <div className="font-mono text-muted">memory: {status.redis?.used_memory_human}</div>
          <div className="font-mono text-muted">ingestion mode: {status.ingestion_execution_mode}</div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">Embedding Model</span><Badge tone="emerald">ready</Badge></div>
          <div className="font-mono text-muted">{status.embedding_model?.model_name}</div>
          <div className="font-mono text-muted">{status.embedding_model?.dimensions} dims (L2 normalized)</div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">Cross-Encoder Reranker</span><Badge tone={status.reranker?.loaded ? "emerald" : "cobalt"}>{status.reranker?.loaded ? "loaded" : "lazy"}</Badge></div>
          <div className="font-mono text-muted">{status.reranker?.model}</div>
        </div>
        <div className="panel-card p-4 space-y-2 text-xs">
          <div className="flex justify-between"><span className="font-semibold">Local OCR Engine</span><Badge tone="amber">{status.ocr?.active_backend}</Badge></div>
          <div className="font-mono text-muted">RapidOCR: {String(status.ocr?.rapidocr_available)}</div>
          <div className="font-mono text-muted">Tesseract: {String(status.ocr?.tesseract_available)}</div>
        </div>
      </div>
    </div>
  );
}

export function AuditLogsPage() {
  const [logs, setLogs] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [actionFilter, setActionFilter] = useState("");
  const [err, setErr] = useState("");

  const load = () => {
    setErr("");
    const q = actionFilter.trim() ? `&action=${encodeURIComponent(actionFilter.trim())}` : "";
    apiRequest(`/api/v1/audit?page_size=50${q}`)
      .then((r) => {
        setLogs(r.items || []);
        setTotal(r.total || 0);
      })
      .catch((e) => setErr(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <PageHeader title="Security Audit Logs" subtitle={`${total} immutable security & administrative events`} />
      {err && <div className="mb-3 p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">{err}</div>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          load();
        }}
        className="flex gap-2 mb-4"
      >
        <input value={actionFilter} onChange={(e) => setActionFilter(e.target.value)} placeholder="Filter by action (e.g. document., auth., mcp.)..." className="input-field" />
        <button type="submit" className="btn-secondary">Filter</button>
      </form>

      <div className="panel-card overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-muted border-b border-rule bg-surface/40">
              <th className="py-2.5 px-3">Timestamp</th>
              <th className="py-2.5 px-3">Action</th>
              <th className="py-2.5 px-3">Actor</th>
              <th className="py-2.5 px-3">Resource</th>
              <th className="py-2.5 px-3">Outcome</th>
              <th className="py-2.5 px-3">Correlation ID</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-rule/60 font-mono">
            {logs.map((l) => (
              <tr key={l.id}>
                <td className="py-2 px-3 text-muted text-[11px]">{l.created_at.slice(0, 19).replace("T", " ")}</td>
                <td className="py-2 px-3 text-ink">{l.action}</td>
                <td className="py-2 px-3 text-muted">{l.actor_email || "—"}</td>
                <td className="py-2 px-3 text-muted">{l.resource_type} {l.resource_id?.slice(0, 8)}</td>
                <td className="py-2 px-3"><StatusBadge status={l.outcome} /></td>
                <td className="py-2 px-3 text-muted text-[11px]">{l.correlation_id?.slice(0, 12) || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
