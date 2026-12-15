export type Role = "admin" | "analyst" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login: string | null;
  google_linked?: boolean;
  approval_pending?: boolean;
}

export interface Doc {
  id: number;
  title: string;
  source_type: string;
  filename: string | null;
  size_bytes: number;
  status: string;
  error: string | null;
  category: string | null;
  summary: string | null;
  keywords: { keyword: string; score: number }[];
  entities: { text: string; label: string }[];
  word_count: number;
  chunk_count: number;
  duplicate_chunks: number;
  created_at: string;
  processed_at: string | null;
  entries?: Entry[];
}

export interface Entry {
  id: number;
  document_id: number;
  document_title: string | null;
  source_type: string | null;
  chunk_index: number;
  title: string;
  content: string;
  category: string | null;
  keywords: string[];
  embedding_model: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface Source {
  rank: number;
  entry_id: number | null;
  document_id: number | null;
  attachment?: boolean; // a file attached to the chat, not a knowledge-base entry
  title: string;
  category: string | null;
  score: number;
  vector_score: number;
  keyword_score: number;
  excerpt: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  mode: string | null;
  feedback: number | null;
  attachments?: ChatFile[];
  created_at: string;
  pending?: boolean;
}

export interface ChatFile {
  id: number;
  filename: string;
  kind: string;
  size_bytes: number;
  chars: number;
  image?: boolean;
}

export interface Conversation {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
  messages?: ChatMessage[];
}

export interface Activity {
  id: number;
  type: string;
  message: string;
  level: string;
  details: Record<string, unknown> | null;
  created_at: string;
}

export interface Health {
  status: string;
  version: string;
  database: { ok: boolean; dialect: string; vector_search: string };
  embeddings: { name: string; dimension: number; semantic: boolean; fallback_reason: string | null };
  llm: { configured: string; active: string; model: string; anthropic_key_configured: boolean; groq_key_configured?: boolean; gemini_key_configured?: boolean; generative: boolean;
    chain?: string[]; last_errors?: Record<string, { reason: string; detail: string; at: number }>; keys?: Record<string, { keys: number; ready: number; resting: { key: string; reason: string; seconds_left: number }[] }> };
  ner_engine: string;
  google_signin?: boolean;
  storage?: { backend: string; description: string; persistent: boolean };
  queue: { processing: number };
  errors_24h: number;
  disk: { free_gb: number; total_gb: number };
  uptime_seconds: number;
  python: string;
}

export interface ColumnProfile {
  name: string;
  kind: string;
  dtype: string;
  missing: number;
  unique: number;
  sample: string[];
  min?: number;
  max?: number;
  mean?: number;
  top_values?: Record<string, number>;
}

export interface Dataset {
  id: number;
  name: string;
  filename: string;
  rows: number;
  profile: {
    rows: number;
    columns: ColumnProfile[];
    suggestions: { task: string; targets?: string[]; date_columns?: string[] }[];
    preview: Record<string, unknown>[];
  };
  created_at: string;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Metrics = Record<string, any>;

export interface MLModel {
  id: number;
  name: string;
  dataset_id: number | null;
  task: string;
  algorithm: string;
  target: string | null;
  features: string[];
  params: Record<string, unknown>;
  metrics: Metrics;
  status: string;
  error: string | null;
  training_seconds: number | null;
  created_at: string;
}

export interface PredictionRun {
  id: number;
  model_id: number;
  input_rows: number;
  summary: Metrics | null;
  created_at: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  results?: any[];
}
