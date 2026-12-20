export type AnswerStatus =
  | "answered"
  | "insufficient_evidence"
  | "needs_clarification";

export type AnswerBasis =
  | "direct_rule"
  | "source_interpretation"
  | "house_rule_suggestion"
  | "insufficient_evidence";

export interface HealthResponse {
  status: "ok" | "degraded";
  qdrant_connected: boolean;
  games_loaded: number;
  chunks_available: boolean;
  llm_loaded: boolean;
  model_name: string;
  error?: string | null;
}

export interface GameInfo {
  game_id: string;
  game_name: string;
  year?: number | null;
  players?: string | null;
  playing_time?: string | null;
  difficulty?: string | null;
  alternate_names: string[];
}

export interface ChatRequest {
  question: string;
  session_id?: string | null;
  game_id?: string | null;
  edition_id?: string | null;
  expansion_id?: string | null;
  language: "vi" | "en";
  limit: number;
  rerank: boolean;
  use_rewrite: boolean;
}

export interface AnswerPayload {
  status: AnswerStatus;
  answer_basis: AnswerBasis;
  answer: string;
  claims: string[];
  citations: string[];
  caveats: string[];
  clarification_question?: string | null;
  model_name?: string | null;
}

export interface SourceItem {
  source_id?: string;
  id?: string;
  chunk_id?: string;
  chunk_ids?: string[];
  doc_id?: string | null;
  game_id?: string | null;
  title?: string | null;
  heading_path?: string | string[] | null;
  source_url?: string | null;
  source_name?: string | null;
  source_tier?: string | null;
  rights_status?: string | null;
  edition?: string | null;
  expansion_id?: string | null;
  retrieval_score?: number | null;
  rerank_score?: number | null;
  is_neighbor?: boolean;
  text?: string | null;
}

export interface QueryRewriteInfo {
  original_query?: string;
  normalized_query?: string;
  translated_query?: string;
  preserved_terms?: string[];
  ambiguities?: string[];
}

export interface AdaptiveRagInfo {
  enabled?: boolean;
  triggered?: boolean;
  reason?: string | null;
  rounds?: number;
  subqueries?: string[];
  initial_top_score?: number | null;
  final_top_score?: number | null;
  threshold?: number;
}

export interface StreamStepEvent {
  step: string;
  status: "running" | "done";
  label: string;
  elapsed_ms?: number;
  detail?: string;
}

export interface ChatResponse {
  request_id: string;
  session_id?: string | null;
  latency_ms: number;
  timings_ms?: Record<string, number>;
  answer: AnswerPayload;
  sources: SourceItem[];
  warnings: string[];
  classification: Record<string, unknown>;
  query_rewrite?: QueryRewriteInfo | null;
  adaptive_rag?: AdaptiveRagInfo | null;
}

export interface ChunkSourceDetail {
  chunk_id: string;
  doc_id?: string | null;
  game_id?: string | null;
  game_name?: string | null;
  title?: string | null;
  heading_path?: string | string[] | null;
  source_url?: string | null;
  source_name?: string | null;
  source_tier?: string | null;
  rights_status?: string | null;
  edition?: string | null;
  expansion_id?: string | null;
  text: string;
  markdown_content?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  response?: ChatResponse;
  error?: string;
  feedback?: "up" | "down" | null;
}

export function getSourceLabel(source: SourceItem, index: number): string {
  return source.source_id || source.id || `S${index + 1}`;
}

export function getPrimaryChunkId(source: SourceItem | null | undefined): string {
  if (!source) return "";
  return source.chunk_id || source.chunk_ids?.[0] || "";
}

export function formatHeadingPath(
  path: string | string[] | null | undefined,
): string {
  if (!path) return "";
  return Array.isArray(path) ? path.join(" > ") : path;
}
