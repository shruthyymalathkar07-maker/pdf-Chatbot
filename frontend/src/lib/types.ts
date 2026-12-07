export interface User {
  id: string;
  email: string;
  full_name: string;
  avatar_url?: string | null;
  providers: string[];
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  active_document_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AttachmentRef {
  file_id: string;
  filename: string;
  content_type: string;
  file_kind: string;
  url: string;
  source_file_id?: string;
  source_url?: string;
}

export interface Citation {
  document_id: string;
  document_title: string;
  page_number: number;
  excerpt: string;
  score: number;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  modality: string;
  attachments_json?: AttachmentRef[] | null;
  citations_json?: Citation[] | null;
  meta_json?: Record<string, unknown> | null;
  created_at: string;
}

export interface PdfDocument {
  id: string;
  file_id: string;
  title: string;
  page_count: number;
  status:
    | "uploading"
    | "extracting_text"
    | "processing"
    | "generating_embeddings"
    | "ready"
    | "failed";
  error_message?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ImageUsageAllowance {
  limit: number;
  used: number;
  remaining: number;
  allowed: boolean;
  window_hours: number;
  next_reset_at?: string | null;
}

export interface UserSettings {
  theme: string;
  voice_output_enabled: boolean;
  language: string;
  notifications_enabled: boolean;
}
