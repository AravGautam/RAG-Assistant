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

async function fetchWithTimeout(
  url: string,
  options: RequestInit = {},
  timeoutMs = 8000
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export async function checkBackendHealth(): Promise<HealthResponse | null> {
  try {
    const res = await fetchWithTimeout(
      `${API_BASE_URL}/health`,
      { cache: "no-store" },
      3500
    );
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
  const res = await fetchWithTimeout(
    `${API_BASE_URL}/api/v1/auth/me`,
    {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    },
    6000
  );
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
  const res = await fetchWithTimeout(
    `${API_BASE_URL}/api/v1/documents?session_only=${sessionOnly ? "true" : "false"}`,
    {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    },
    8000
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

// ============================================================================
// Hidden Admin Console API
// ============================================================================

export interface AdminLoginResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
}

export interface AdminUserItem {
  user_id: string;
  tenant_id: string;
  username: string;
  email: string;
  workspace_name: string;
  is_active: boolean;
  created_at?: string | null;
  last_login_at?: string | null;
  suspended_at?: string | null;
  document_count: number;
  chunk_count: number;
  image_count: number;
  active_sessions: number;
}

export interface AdminSessionItem {
  session_id: string;
  user_id: string;
  tenant_id: string;
  email: string;
  username: string;
  active: boolean;
  ip_address: string;
  user_agent: string;
  created_at?: string | null;
  expires_at?: string | null;
  logged_out_at?: string | null;
  revoked_by?: string | null;
}

export interface TeamCustomLink {
  label: string;
  url: string;
}

export interface TeamDeveloperItem {
  dev_id: string;
  name: string;
  initials: string;
  role: string;
  email: string;
  portfolio: string;
  github: string;
  linkedin: string;
  bio: string;
  extra_links: TeamCustomLink[];
  order: number;
}

export interface TeamDeveloperUpsertPayload {
  name: string;
  initials?: string;
  role: string;
  email: string;
  portfolio: string;
  github: string;
  linkedin: string;
  bio: string;
  extra_links: TeamCustomLink[];
  order?: number;
}

export interface AdminOverviewResponse {
  total_users: number;
  active_users: number;
  suspended_users: number;
  active_sessions: number;
  total_chunks: number;
  total_images: number;
  users: AdminUserItem[];
  sessions: AdminSessionItem[];
  team: TeamDeveloperItem[];
}

export interface AdminCleanEmbeddingsResponse {
  tenant_id: string;
  text_chunks_deleted: number;
  image_embeddings_deleted: number;
  mongo_docs_deleted: number;
  files_cleared: boolean;
  message: string;
}

export interface AdminDeleteUserResponse {
  user_id: string;
  tenant_id: string;
  sessions_deleted: number;
  documents_deleted: number;
  text_chunks_deleted: number;
  image_embeddings_deleted: number;
  message: string;
}

export async function adminLoginWithPin(pin: string): Promise<AdminLoginResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pin }),
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AdminLoginResponse;
}

export async function adminFetchOverview(
  adminToken: string
): Promise<AdminOverviewResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/overview`, {
    headers: { Authorization: `Bearer ${adminToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AdminOverviewResponse;
}

export async function adminChangePin(
  adminToken: string,
  currentPin: string,
  newPin: string
): Promise<AdminLoginResponse> {
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/change-pin`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${adminToken}`,
    },
    body: JSON.stringify({ current_pin: currentPin, new_pin: newPin }),
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AdminLoginResponse;
}

export async function adminSetUserSuspended(
  adminToken: string,
  userId: string,
  suspended: boolean
): Promise<{ user_id: string; is_active: boolean; revoked_sessions: number; message: string }> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/users/${encodeURIComponent(userId)}/suspend`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${adminToken}`,
      },
      body: JSON.stringify({ suspended }),
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return await res.json();
}

export async function adminDeleteUser(
  adminToken: string,
  userId: string
): Promise<AdminDeleteUserResponse> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/users/${encodeURIComponent(userId)}`,
    {
      method: "DELETE",
      headers: { Authorization: `Bearer ${adminToken}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AdminDeleteUserResponse;
}

export async function adminCleanTenantEmbeddings(
  adminToken: string,
  tenantId: string,
  clearFiles = true
): Promise<AdminCleanEmbeddingsResponse> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/tenants/${encodeURIComponent(tenantId)}/clean-embeddings?clear_files=${clearFiles ? "true" : "false"}`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${adminToken}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as AdminCleanEmbeddingsResponse;
}

export async function adminRevokeSession(
  adminToken: string,
  sessionId: string
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/sessions/${encodeURIComponent(sessionId)}/revoke`,
    {
      method: "POST",
      headers: { Authorization: `Bearer ${adminToken}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
}

export async function adminClearEndedSessions(
  adminToken: string
): Promise<{ status: string; deleted_count: number; message: string }> {
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/sessions/clear-ended`, {
    method: "POST",
    headers: { Authorization: `Bearer ${adminToken}` },
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return await res.json();
}

export async function fetchPublicTeam(): Promise<TeamDeveloperItem[]> {
  const res = await fetchWithTimeout(
    `${API_BASE_URL}/api/v1/team`,
    { cache: "no-store" },
    5000
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  const data = (await res.json()) as { developers: TeamDeveloperItem[] };
  return data.developers || [];
}

export async function adminCreateTeamDeveloper(
  adminToken: string,
  payload: TeamDeveloperUpsertPayload
): Promise<TeamDeveloperItem> {
  const res = await fetch(`${API_BASE_URL}/api/v1/admin/team`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${adminToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as TeamDeveloperItem;
}

export async function adminUpdateTeamDeveloper(
  adminToken: string,
  devId: string,
  payload: TeamDeveloperUpsertPayload
): Promise<TeamDeveloperItem> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/team/${encodeURIComponent(devId)}`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${adminToken}`,
      },
      body: JSON.stringify(payload),
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
  return (await res.json()) as TeamDeveloperItem;
}

export async function adminDeleteTeamDeveloper(
  adminToken: string,
  devId: string
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/admin/team/${encodeURIComponent(devId)}`,
    {
      method: "DELETE",
      headers: { Authorization: `Bearer ${adminToken}` },
    }
  );
  if (!res.ok) throw new ApiError(await parseError(res), res.status);
}
