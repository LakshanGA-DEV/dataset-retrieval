/** Typed client for the DataFindr API. The shapes mirror backend/datafindr/api/views.py. */

export type Confidence = "stated" | "inferred" | "unknown";
export interface Attribute<T = string> { value: T | null; confidence: Confidence; evidence: string | null }
export interface Understanding {
  title: string; engine: string; objective: Attribute; domain: Attribute; task: Attribute; alternative_tasks: string[];
  modality: Attribute; target: Attribute; geography: Attribute; time_period: Attribute; granularity: Attribute;
  min_rows: Attribute<number>; labels_required: Attribute<boolean>; sensitivity: Attribute;
  input_features: Attribute<string[]>; concepts: { name: string; terms: string[]; weight: number }[]; assumptions: string[]; hint: string | null;
}
export interface License { name: string | null; category: string; url: string | null }
export type Access = "direct" | "metadata_only" | "auth_required" | "restricted" | "unverified";
export interface DatasetSummary {
  id: string; provider: string; external_id: string; provider_label: string; name: string; url: string; description: string | null;
  publisher: string | null; domain: string | null; tags: string[]; tasks: string[]; modalities: string[]; formats: string[];
  rows: number | null; verified_rows?: number | null; feature_count: number | null; target: string | null; license: License;
  published_at: string | null; updated_at: string | null; access: Access; access_note: string | null; size_bytes: number | null;
  geography: string | null; time_coverage: string | null; missing_values: number | null; last_fetched_at: string;
  saved: boolean; inspection: "full" | "partial" | "metadata_only";
}
export interface DatasetFile { name: string; url: string; size_bytes: number | null; format: string | null }
export interface Feature { name: string; type: string | null; description: string | null; role: string }
export interface DatasetDetail extends DatasetSummary {
  features: Feature[]; files: DatasetFile[]; documentation_url: string | null; citation: string | null; doi: string | null;
  source_urls: string[]; raw: Record<string, unknown>; provider_rows: number | null; first_seen_at: string;
}
export interface Dimension {
  key: string; label: string; weight: number; score: number | null; evidence_level: number; reasons: string[];
  missing: string[]; assumptions: string[];
}
export interface Evaluation {
  version: string; overall: number; rank_score: number; evidence: number; relevance: number;
  task_compatibility: number | null; quality: number | null; dimensions: Dimension[];
}
export interface Explanation {
  summary: string; strengths: string[]; weaknesses: string[]; limitations: string[]; use_cases: string[];
  preprocessing: Preparation[]; models: { model: string; why: string }[]; assumptions: string[];
}
export interface Duplicate { provider: string; label: string; name: string; url: string; reason: string }
export interface Result {
  rank: number; evaluation: Evaluation; explanation: Explanation; duplicates: Duplicate[]; dataset: DatasetSummary;
}
export interface Job {
  id: string; kind: "search" | "inspect"; subject_id: string; label: string; status: string; progress: number; stage: string;
  error: string | null; created_at: string; finished_at: string | null; seen: boolean;
}
export interface ProviderRun {
  provider: string; label: string; status: string; queries_ok: number; queries_total: number; result_count: number;
  reported_total: number | null; latency_ms: number | null; from_cache: boolean; fetched_at: string | null; message: string | null;
}
export interface Insights {
  retrieved: number; unique: number; duplicates: number; relevant: number; strong: number; sources_ok: number;
  sources_total: number; downloadable: number; open_license: number; average_relevance: number | null;
  by_modality: Record<string, number>; by_provider: Record<string, number>;
}
export interface Gaps {
  outcome: "matches" | "no_match" | "no_results" | "not_searched"; headline: string;
  gaps: { requirement: string; finding: string; suggestion: string; severity: string }[];
  unsupported_assumptions: string[]; alternatives: string[]; collection_advice: string[]; searched: string[]; not_searched: string[];
}
export interface Search {
  id: string; parent_id: string | null; title: string; status: string; understanding: Understanding | null;
  queries: { text: string; kind: string }[]; insights: Insights | null; gaps: Gaps | null; scoring_version: string | null;
  demo: boolean; created_at: string; completed_at: string | null; providers: ProviderRun[]; job: Job | null;
  request: { weights?: Record<string, number> | null } | null;
}
export interface HistoryItem {
  id: string; title: string; status: string; demo: boolean; created_at: string; parent_id: string | null; relevant: number | null;
  sources_ok: number | null; sources_total: number | null; domain: string | null; outcome: string | null; top: string[];
  top_score: number | null;
}
export interface Column {
  name: string; type: string; missing: number; missing_share: number; unique: number; issues: string[];
  stats: Record<string, number | string | null> | null; histogram: { from: number; to: number; count: number }[];
  top_values: { value: string; count: number }[]; outliers: number | null;
  /** Marks such as "?" that stand for a missing value, with their counts. */
  placeholders?: Record<string, number>;
  /** A number such as -999 that may stand for a missing value. It is not removed. */
  code_for_unknown?: number;
}
/** How strongly columns go together, from 0 to 1. */
export interface Relations { columns: string[]; values: (number | null)[][]; rows: number; sampled: boolean; left_out: number }
export interface Profile {
  level: "full" | "partial"; rows: number; verified_rows: number | null; column_count: number; columns: Column[];
  missing_cells: number; duplicate_rows: number; warnings: string[]; format: string; member: string | null; file_bytes: number;
  preview: { columns: string[]; rows: (string | number | boolean | null)[][] }; file_name: string; file_url: string;
  sha256: string; inspected_at: string;
  balance: { column: string; classes: { value: string; count: number }[]; ratio: number } | null;
  relations?: Relations | null; target_column?: string | null;
}
export interface Preparation { step: string; why: string }
export interface FileCheck {
  /** A Jupyter notebook as text, or null for pictures. */
  notebook: string | null; profile: Profile; quality: number; reasons: string[]; preprocessing: Preparation[]; expected: string[]; recognised: string[];
}
export interface DatasetView {
  dataset: DatasetDetail; profile: Profile | null; evaluation: Evaluation | null; explanation: Explanation | null;
  duplicates: Duplicate[]; rank: number | null; search: { id: string; title: string } | null; job: Job | null;
  similar: SimilarDataset[]; loading_code: LoadingCode[]; inspectable: { name: string; url: string; size_bytes: number | null }[];
}
export interface SimilarDataset { id: string; name: string; provider: string; provider_label: string; rows: number | null; modality: string | null }
export interface LoadingCode { title: string; install: string; code: string }
export interface Provider {
  id: string; label: string; homepage: string; docs: string | null; description: string; state: string; auth: string;
  hint: string | null;
}
export interface Collection {
  id: string; name: string; created_at: string;
  items: { note: string; added_at: string; search_id: string | null; dataset: DatasetSummary }[];
}
export interface Combination {
  left: string; right: string; verdict: string; column_similarity: number; shared_columns: string[]; join_candidates: string[];
  type_conflicts: string[]; license: string; problems: string[]; notes: string[]; basis: string;
}
export interface Comparison {
  datasets: { dataset: DatasetDetail; evaluation: Evaluation | null; explanation: Explanation | null }[];
  rows: { label: string; values: (string | null)[] }[]; combinations: Combination[]; search: { id: string; title: string } | null;
}
export interface Explorer {
  total: number; page: number; size: number; items: DatasetSummary[];
  facets: { provider: Record<string, number>; modality: Record<string, number>; license: Record<string, number>; total: number; inspected: number };
}
export interface AppConfig { version: string; demo: boolean; scoring_version: string; engine: string; max_upload_bytes: number; search_retention_days: number }
export interface Extracted { title: string | null; description: string | null; confidence: string; warnings: string[] }
export interface Refinement {
  domain?: string; task?: string; target?: string; modality?: string; geography?: string; time_period?: string; min_rows?: number;
  keywords?: string[];
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function call<T>(path: string, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { credentials: "same-origin", ...options });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("The DataFindr server cannot be reached. Check that it is running.", 0);
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new ApiError(body?.detail ?? `The server answered with an error (${response.status}).`, response.status);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}
const send = (method: string, body?: unknown): RequestInit => ({
  method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  config: () => call<AppConfig>("/config"),
  providers: () => call<Provider[]>("/providers"),
  createSearch: (body: { title: string; description?: string; providers?: string[] }) => call<Search>("/searches", send("POST", body)),
  search: (id: string, signal?: AbortSignal) => call<Search>(`/searches/${id}`, { signal }),
  results: (id: string) => call<Result[]>(`/searches/${id}/results`),
  refine: (id: string, body: Refinement) => call<Search>(`/searches/${id}/refine`, send("POST", body)),
  setWeights: (id: string, weights: Record<string, number> | null) => call<Result[]>(`/searches/${id}/weights`, send("PUT", { weights })),
  retry: (id: string) => call<Search>(`/searches/${id}/retry`, send("POST")),
  cancel: (id: string) => call<{ cancelled: boolean }>(`/searches/${id}/cancel`, send("POST")),
  removeSearch: (id: string) => call<void>(`/searches/${id}`, { method: "DELETE" }),
  history: (q: string, page: number) =>
    call<{ total: number; items: HistoryItem[] }>(`/searches?${new URLSearchParams({ q, page: String(page) })}`),
  explore: (params: Record<string, string>) => call<Explorer>(`/datasets?${new URLSearchParams(params)}`),
  dataset: (id: string, searchId?: string | null) =>
    call<DatasetView>(`/datasets/${id}${searchId ? `?search_id=${searchId}` : ""}`),
  inspect: (id: string, url?: string) => call<Job>(`/datasets/${id}/inspect`, send("POST", url ? { url } : undefined)),
  job: (id: string) => call<Job>(`/jobs/${id}`),
  compare: (ids: string[], searchId?: string | null) =>
    call<Comparison>("/compare", send("POST", { dataset_ids: ids, search_id: searchId || null })),
  compareReport: async (ids: string[], searchId?: string | null) => {
    const response = await fetch("/api/compare/report", send("POST", { dataset_ids: ids, search_id: searchId || null }));
    if (!response.ok) throw new ApiError("The report could not be created.", response.status);
    return response.blob();
  },
  collections: () => call<Collection[]>("/collections"),
  createCollection: (name: string) => call<Collection>("/collections", send("POST", { name })),
  renameCollection: (id: string, name: string) => call<unknown>(`/collections/${id}`, send("PATCH", { name })),
  removeCollection: (id: string) => call<void>(`/collections/${id}`, { method: "DELETE" }),
  saveItem: (id: string, datasetId: string, body: { search_id?: string | null; note?: string }) =>
    call<unknown>(`/collections/${id}/items/${datasetId}`, send("PUT", body)),
  removeItem: (id: string, datasetId: string) => call<void>(`/collections/${id}/items/${datasetId}`, { method: "DELETE" }),
  notifications: () => call<{ unseen: number; items: Job[] }>("/notifications"),
  markSeen: () => call<void>("/notifications/seen", send("POST")),
  workspace: () => call<{ exists: boolean; searches: number; collections: number; saved: number }>("/workspace"),
  deleteWorkspace: () => call<void>("/workspace", { method: "DELETE" }),
  upload: (file: File) => {
    const body = new FormData();
    body.append("file", file);
    return call<Extracted>("/documents", { method: "POST", body });
  },
  check: (file: File, title: string) => {
    const body = new FormData();
    body.append("file", file);
    if (title.trim()) body.append("title", title.trim());
    return call<FileCheck>("/check", { method: "POST", body });
  },
};
