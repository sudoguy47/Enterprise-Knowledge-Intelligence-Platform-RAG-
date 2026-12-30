const TOKEN_KEY = "ekip_access_token";
const REFRESH_KEY = "ekip_refresh_token";
const WS_KEY = "ekip_workspace_id";

export function getAccessToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setTokens(access: string, refresh?: string, workspaceId?: string) {
  localStorage.setItem(TOKEN_KEY, access);
  if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  if (workspaceId) localStorage.setItem(WS_KEY, workspaceId);
}

export function clearTokens() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(WS_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_KEY);
}

export function getWorkspaceId(): string | null {
  return localStorage.getItem(WS_KEY);
}

export function setWorkspaceId(wsId: string) {
  localStorage.setItem(WS_KEY, wsId);
}

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function apiRequest<T = any>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAccessToken();
  const wsId = getWorkspaceId();
  const headers = new Headers(options.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (wsId && !headers.has("X-Workspace-ID")) {
    headers.set("X-Workspace-ID", wsId);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code = "api_error";
    try {
      const errData = await res.json();
      if (errData?.error?.message) {
        msg = errData.error.message;
        code = errData.error.code || code;
      } else if (errData?.detail) {
        if (typeof errData.detail === "string") {
          msg = errData.detail;
        } else if (Array.isArray(errData.detail)) {
          msg = errData.detail.map((d: any) => d?.msg || String(d)).join("; ");
        } else {
          msg = JSON.stringify(errData.detail);
        }
      }
    } catch {
      // keep status text
    }
    throw new ApiError(msg, res.status, code);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export async function streamChat(
  payload: Record<string, unknown>,
  handlers: {
    onTrace?: (data: any) => void;
    onToken?: (text: string) => void;
    onCitations?: (data: any) => void;
    onDone?: (data: any) => void;
    onError?: (err: Error) => void;
  }
): Promise<void> {
  const token = getAccessToken();
  const wsId = getWorkspaceId();
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (wsId) headers["X-Workspace-ID"] = wsId;

  try {
    const res = await fetch("/api/v1/chat/stream", {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
    });
    if (!res.ok || !res.body) {
      const txt = await res.text();
      throw new ApiError(txt || `Stream failed (${res.status})`, res.status);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";
      for (const block of blocks) {
        const lines = block.split("\n");
        let eventType = "message";
        let dataStr = "";
        for (const line of lines) {
          if (line.startsWith("event:")) eventType = line.slice(6).trim();
          else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
        }
        if (!dataStr) continue;
        const parsed = JSON.parse(dataStr);
        if (eventType === "retrieval_trace") handlers.onTrace?.(parsed);
        else if (eventType === "token") handlers.onToken?.(parsed.text || "");
        else if (eventType === "citations") handlers.onCitations?.(parsed);
        else if (eventType === "done") handlers.onDone?.(parsed);
      }
    }
  } catch (err) {
    handlers.onError?.(err instanceof Error ? err : new Error(String(err)));
  }
}
