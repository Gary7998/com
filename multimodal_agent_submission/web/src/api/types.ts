// ---- Request / Response types matching api/schemas.py ------------------

export interface ChatRequest {
  query: string;
  image_path?: string | null;
  use_vl_model: boolean;
  session_id: string;
}

export interface EvidenceItem {
  chunk_id: string;
  score: number;
  metadata: Record<string, unknown>;
  text: string;
}

export interface RelatedImage {
  image_path: string;
  filename: string;
  reason: string;
  source_chunk_id: string;
}

export interface ChatResponse {
  answer: string;
  confidence: string;
  intent: Record<string, unknown>;
  search_queries: string[];
  retrieved_chunks: Record<string, unknown>[];
  selected_evidence: EvidenceItem[];
  sources: string[];
  related_images: RelatedImage[];
  log_path: string | null;
}

export interface SystemStatus {
  python_env: string;
  cuda_available: boolean;
  gpu_name: string | null;
  vl_model_ready: boolean;
  vl_model_path: string;
  embedding_model_ready: boolean;
  embedding_model_path: string;
  chroma_ready: boolean;
  chroma_path: string;
}

export interface KBStatus {
  manual_count: number;
  chunk_count: number;
  chroma_count: number;
  policy_kb_ready: boolean;
  last_build_time: string | null;
  kb_exists: boolean;
}

export interface ImageUploadResponse {
  image_path: string;
  preview_url: string;
  filename: string;
}

// ---- Frontend-only message type ---------------------------------------

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  imageUrl?: string;
  createdAt: string;
  confidence?: string;
  sources?: string[];
  evidence?: EvidenceItem[];
  relatedImages?: RelatedImage[];
  logPath?: string | null;
}
