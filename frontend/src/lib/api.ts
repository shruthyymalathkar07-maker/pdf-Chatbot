import type {
  ChatMessage,
  Conversation,
  ImageUsageAllowance,
  PdfDocument,
  User,
  UserSettings,
} from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");

let sessionToken: string | null = null;

export function setSessionToken(token: string | null) {
  sessionToken = token;
}

export function getSessionToken(): string | null {
  return sessionToken;
}

export function getApiBase(): string {
  return API_BASE;
}

export function getProtectedFileUrl(relativeOrFileUrl: string): string {
  if (relativeOrFileUrl.startsWith("http")) return relativeOrFileUrl;
  return `${API_BASE}${relativeOrFileUrl}`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (sessionToken) {
    headers.set("Authorization", `Bearer ${sessionToken}`);
  }
  if (!(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: "include",
  });

  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (data.detail && typeof data.detail.message === "string") {
        message = data.detail.message;
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(message);
  }

  if (resp.status === 204) return undefined as T;
  return resp.json() as Promise<T>;
}

export const api = {
  // Auth
  getMe: () => request<User>("/auth/me"),
  loginEmail: (email: string, password: string) =>
    request<{ user: User; access_token: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  registerEmail: (email: string, password: string, full_name: string) =>
    request<{ user: User; access_token: string }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  getAuthProviders: () =>
    request<{ google_enabled: boolean; apple_enabled: boolean; email_enabled: boolean }>(
      "/auth/providers"
    ),

  // Users
  updateProfile: (full_name: string) =>
    request<User>("/users/profile", {
      method: "PATCH",
      body: JSON.stringify({ full_name }),
    }),

  // Conversations
  listConversations: (q?: string) =>
    request<Conversation[]>(
      q ? `/conversations?q=${encodeURIComponent(q)}` : "/conversations"
    ),
  createConversation: (title = "New Chat") =>
    request<Conversation>("/conversations", {
      method: "POST",
      body: JSON.stringify({ title }),
    }),
  getMessages: (conversationId: string) =>
    request<ChatMessage[]>(`/conversations/${conversationId}/messages`),
  renameConversation: (conversationId: string, title: string) =>
    request<Conversation>(`/conversations/${conversationId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (conversationId: string) =>
    request<{ deleted: boolean }>(`/conversations/${conversationId}`, {
      method: "DELETE",
    }),

  // Chat streaming
  async streamMessage(
    payload: { conversation_id?: string | null; content: string },
    callbacks: {
      onMeta?: (meta: { conversation_id: string; conversation_title: string }) => void;
      onDelta?: (delta: string) => void;
      onDone?: (done: { message_id: string; content: string }) => void;
      onError?: (err: string) => void;
    }
  ) {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (sessionToken) headers["Authorization"] = `Bearer ${sessionToken}`;

    const resp = await fetch(`${API_BASE}/messages/stream`, {
      method: "POST",
      headers,
      credentials: "include",
      body: JSON.stringify(payload),
    });

    if (!resp.ok || !resp.body) {
      const txt = await resp.text();
      throw new Error(txt || `Stream failed (${resp.status})`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";

      for (const block of lines) {
        const line = block.trim();
        if (!line.startsWith("data: ")) continue;
        try {
          const evt = JSON.parse(line.slice(6));
          if (evt.type === "meta") callbacks.onMeta?.(evt);
          else if (evt.type === "delta") callbacks.onDelta?.(evt.delta);
          else if (evt.type === "done") callbacks.onDone?.(evt);
          else if (evt.type === "error") callbacks.onError?.(evt.error);
        } catch {
          // ignore malformed event
        }
      }
    }
  },

  regenerateMessage: (conversationId: string) =>
    request<ChatMessage>(`/messages/${conversationId}/regenerate`, { method: "POST" }),

  // Files & PDFs & RAG
  uploadImage: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ file_id: string; filename: string; url: string }>("/files/upload-image", {
      method: "POST",
      body: fd,
    });
  },
  uploadPdf: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<PdfDocument>("/pdf/upload", {
      method: "POST",
      body: fd,
    });
  },
  listPdfs: () => request<PdfDocument[]>("/pdf"),
  deletePdf: (documentId: string) =>
    request<{ deleted: boolean }>(`/pdf/${documentId}`, { method: "DELETE" }),

  queryRag: (payload: {
    question: string;
    document_ids?: string[];
    conversation_id?: string | null;
    style?: string;
  }) =>
    request<{
      answer: string;
      grounded: boolean;
      citations: Array<{
        document_id: string;
        document_title: string;
        page_number: number;
        excerpt: string;
        score: number;
      }>;
      conversation_id: string;
      message_id: string;
    }>("/rag/query", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Images
  understandImage: (payload: {
    file_id: string;
    question: string;
    conversation_id?: string | null;
  }) =>
    request<{ conversation_id: string; message_id: string; analysis: string }>(
      "/images/understand",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  generateImage: (payload: { prompt: string; conversation_id?: string | null }) =>
    request<{
      conversation_id: string;
      message_id: string;
      file_id: string;
      image_url: string;
      allowance: ImageUsageAllowance;
    }>("/images/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  editImage: (payload: {
    source_file_id: string;
    instruction: string;
    conversation_id?: string | null;
  }) =>
    request<{
      conversation_id: string;
      message_id: string;
      source_file_id: string;
      source_url: string;
      edited_file_id: string;
      edited_url: string;
    }>("/images/edit", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Voice
  voiceTurn: (transcript: string, conversationId?: string | null) => {
    const fd = new FormData();
    fd.append("transcript", transcript);
    if (conversationId) fd.append("conversation_id", conversationId);
    return request<{ transcript: string; response_text: string; voice_session_id: string }>(
      "/voice/turn",
      { method: "POST", body: fd }
    );
  },

  // Usage & Settings
  getImageAllowance: () => request<ImageUsageAllowance>("/usage/image-allowance"),
  getUsageSummary: () =>
    request<{
      image_generation: ImageUsageAllowance;
      documents_count: number;
      rag_queries_count: number;
    }>("/usage/summary"),
  getSettings: () => request<UserSettings>("/settings"),
  updateSettings: (payload: Partial<UserSettings>) =>
    request<UserSettings>("/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  clearAllConversations: () =>
    request<{ cleared: boolean }>("/settings/conversations", { method: "DELETE" }),
  clearAllDocuments: () =>
    request<{ cleared: boolean }>("/settings/documents", { method: "DELETE" }),
};
