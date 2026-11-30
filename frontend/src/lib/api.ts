export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

export interface UserProfile {
  user_id: string;
  tenant_id: string;
  session_id: string;
  username: string;
  email: string;
  workspace_name: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface Citation {
  source_id: number;
  filename: string;
  page: number;
  chunk_index: number;
  content: string;
  score: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  elapsedSec?: number;
  effectiveQuery?: string;
}

export interface DocumentListResponse {
  documents: string[];
  total_documents: number;
  total_chunks: number;
  tenant_id: string;
}

export interface DocumentUploadResponse {
  filename: string;
  total_pages: number;
  total_chunks: number;
  total_characters: number;
  tenant_id: string;
  session_id: string;
  message: string;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  mongo_connected: boolean;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return data.detail[0].msg;
  } catch {
    // ignore JSON parse failure
  }
  return res.statusText || `Request failed (${res.status})`;
}

export async function checkBackendHealth(): Promise<HealthResponse | null> {
  try {
    const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as HealthResponse;
  } catch {
    return null;
  }
}

export async function registerUser(payload: {
  username: string;
  email: string;
  password: string;
  workspace_name?: string;
}): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AuthResponse;
}

export async function loginUser(payload: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AuthResponse;
}

export async function fetchCurrentUser(token: string): Promise<UserProfile> {
  const res = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as UserProfile;
}

export async function logoutUser(token: string): Promise<void> {
  try {
    await fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    // ignore network failure during logout
  }
}

export async function listDocuments(
  token: string,
  sessionOnly = false
): Promise<DocumentListResponse> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/documents?session_only=${sessionOnly ? "true" : "false"}`,
    {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as DocumentListResponse;
}

export async function uploadDocument(
  token: string,
  file: File,
  clearExisting = false,
  onUploadProgress?: (fraction: number) => void
): Promise<DocumentUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const url = `${API_BASE_URL}/api/v1/documents/upload?clear_existing=${clearExisting ? "true" : "false"}`;

  if (!onUploadProgress) {
    const res = await fetch(url, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: formData,
    });
    if (!res.ok) throw new ApiError(await parseError(res), res.status);
    return (await res.json()) as DocumentUploadResponse;
  }

  return await new Promise<DocumentUploadResponse>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && evt.total > 0) {
        onUploadProgress(Math.min(1, evt.loaded / evt.total));
      }
    };

    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText || "{}");
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed as DocumentUploadResponse);
        } else {
          const msg =
            typeof parsed?.detail === "string"
              ? parsed.detail
              : xhr.statusText || `Upload failed (${xhr.status})`;
          reject(new ApiError(msg, xhr.status));
        }
      } catch {
        reject(new ApiError(xhr.statusText || `Upload failed (${xhr.status})`, xhr.status));
      }
    };

    xhr.onerror = () => reject(new Error("Network error while uploading document."));
    xhr.send(formData);
  });
}

export async function deleteDocument(token: string, filename: string): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/documents/${encodeURIComponent(filename)}`,
    {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
}

export async function clearWorkspaceDocuments(
  token: string,
  sessionOnly = false
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/documents/clear-all?session_only=${sessionOnly ? "true" : "false"}`,
    {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
}

export function getRawDocumentUrl(filename: string, token: string, page?: number): string {
  const base = `${API_BASE_URL}/api/v1/documents/raw/${encodeURIComponent(filename)}?token=${encodeURIComponent(token)}`;
  return page ? `${base}&p=${page}#page=${page}&view=FitH` : base;
}

export async function fetchRawDocumentText(filename: string, token: string): Promise<string> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/documents/raw/${encodeURIComponent(filename)}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return await res.text();
}

export async function streamRagChat(params: {
  token: string;
  query: string;
  targetDoc?: string | null;
  chatHistory: Array<{ role: string; content: string }>;
  sessionOnly: boolean;
  onToken: (token: string) => void;
  onCitations: (citations: Citation[]) => void;
  onMeta?: (effectiveQuery: string) => void;
}): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/v1/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${params.token}`,
    },
    body: JSON.stringify({
      query: params.query,
      filter: params.targetDoc ? { filename: params.targetDoc } : null,
      chat_history: params.chatHistory,
      session_only: params.sessionOnly,
    }),
  });

  if (!res.ok) {
    throw new ApiError(await parseError(res), res.status);
  }
  if (!res.body) {
    throw new Error("Streaming response body is empty.");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";

    for (const frame of frames) {
      const lines = frame.split("\n");
      let eventName = "message";
      let dataStr = "";

      for (const rawLine of lines) {
        const line = rawLine.trim();
        if (line.startsWith("event:")) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
          dataStr += line.slice(5).trim();
        }
      }

      if (!dataStr || dataStr === "[DONE]" || eventName === "done") continue;

      try {
        const parsed = JSON.parse(dataStr);
        if (eventName === "meta" && parsed.effective_query && params.onMeta) {
          params.onMeta(parsed.effective_query);
        } else if (eventName === "token" && typeof parsed.token === "string") {
          params.onToken(parsed.token);
        } else if (eventName === "citations" && Array.isArray(parsed.citations)) {
          params.onCitations(parsed.citations);
        } else if (eventName === "error") {
          throw new Error(parsed.error || "Stream generation failed.");
        }
      } catch (err) {
        if (err instanceof Error && eventName === "error") throw err;
      }
    }
  }
}
