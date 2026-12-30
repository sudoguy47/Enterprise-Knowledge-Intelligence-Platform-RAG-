export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
  permissions?: string[];
  organization_id: string;
  organization_name: string;
  workspace_id: string;
  workspace_name: string;
}

export interface DocumentItem {
  id: string;
  title: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  category: string;
  tags: string[];
  acl_visibility: string;
  status: string;
  current_version_number: number;
  page_count: number;
  chunk_count: number;
  char_count: number;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CitationItem {
  id: string;
  marker: string;
  document_id: string;
  chunk_id: string;
  document_title: string;
  filename: string;
  page_number: number;
  section_title: string;
  quote_excerpt: string;
  char_start?: number;
  char_end?: number;
  relevance_score: number;
  verified: boolean;
  verification_note: string;
}

export interface IngestionJobItem {
  id: string;
  document_id: string;
  version_id: string;
  filename?: string;
  document_title?: string;
  status: string;
  current_stage: string;
  progress_pct: number;
  retry_count: number;
  stage_history: Array<{
    stage: string;
    status: string;
    duration_ms: number;
    timestamp: string;
    detail: string;
  }>;
  error_stage?: string | null;
  error_message?: string | null;
  total_duration_ms: number;
  created_at: string;
}

export interface RetrievalHit {
  chunk_id: string;
  document_id: string;
  document_title: string;
  filename: string;
  page_number: number;
  section_title: string;
  content: string;
  dense_score?: number;
  sparse_score?: number;
  fusion_score?: number;
  fusion_method?: string;
  rerank_score?: number;
  rerank_prob?: number;
  backend?: string;
  exact_phrase_match?: boolean;
}

export interface EvalRunItem {
  id: string;
  dataset_id: string;
  name: string;
  config_json: Record<string, unknown>;
  retrieval_metrics: Record<string, number>;
  generation_metrics: Record<string, number>;
  avg_latency_ms: number;
  status: string;
  case_count: number;
  created_at: string;
}
