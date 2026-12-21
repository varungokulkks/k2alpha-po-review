// Types and calls for the Python API (src/server/main.py). The UI only displays what the API computes.

export type Decision = "auto_clear" | "review";
export type PoStatus = "open" | "in_review" | "approved";
export type QueueEventKind =
  | "created"
  | "new_version"
  | "duplicate"
  | "older_version"
  | "conflict"
  | "opened"
  | "approved"
  | "approval_blocked";

export interface Ratio {
  numerator: number;
  denominator: number;
  value: number | null;
  display: string;
}

export interface Recommendation {
  ruleId: string;
  decision: Decision;
  label: string;
  reasons: { code: string; text: string }[];
}

export interface RuleView {
  id: string;
  name: string;
  description: string;
}

export interface RuleEvaluation {
  ruleId: string;
  overall: { clearRate: Ratio; incorrectClearRate: Ratio };
  scans: { clearRate: Ratio; incorrectClearRate: Ratio };
  rows: { poId: string; source: "digital" | "scan"; decision: Decision; verified: "clear" | "review"; incorrectClear: boolean }[];
}

export interface Config {
  quote: { quoteId: string; sku: string; quantity: number; unitPriceDisplay: string };
  activeRule: RuleView;
  lowConfidenceThreshold: number;
  rules: RuleView[];
  evaluations: RuleEvaluation[];
  verifiedNotes: Record<string, string>;
}

export interface FieldCheck {
  field: "sku" | "quantity" | "unitPrice";
  label: string;
  poDisplay: string;
  quoteDisplay: string;
  match: boolean;
}

export interface VersionView {
  version: number;
  source: "digital" | "scan";
  confidenceDisplay: string;
  lowConfidence: boolean;
  checks: FieldCheck[];
  recommendation: Recommendation;
}

export interface RecordView {
  poId: string;
  currentVersion: number;
  status: PoStatus;
  approvedVersion: number | null;
  correction: { fromVersion: number; toVersion: number; during: PoStatus } | null;
  versions: Record<string, VersionView>;
}

export interface QueueEvent {
  seq: number;
  at: string;
  poId: string;
  version: number;
  kind: QueueEventKind;
  message: string;
}

export interface BlockedAction {
  poId: string;
  viewedVersion: number;
  currentVersion: number;
  changes: { field: string; label: string; from: string; to: string }[];
  before: Recommendation;
  after: Recommendation;
}

export interface QueueView {
  records: RecordView[];
  events: QueueEvent[];
  openedVersion: number | null;
  blocked: BlockedAction | null;
}

/** What the operator has done. The server rebuilds the queue by replaying it over the fixtures. */
export type Action =
  | { type: "open"; poId: string; at: string }
  | { type: "deliver"; delivery: "v1" | "v2"; at: string }
  | { type: "approve"; poId: string; version: number; at: string };

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public body: { error?: string; code?: string; blocked?: BlockedAction } | null,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init: RequestInit & { timeoutMs?: number } = {}): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), init.timeoutMs ?? 15000);
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { "content-type": "application/json" }, signal: controller.signal });
  } catch (err) {
    const timedOut = (err as Error).name === "AbortError";
    throw new ApiError(timedOut ? "The server did not respond in time." : "The server could not be reached.", 0, null);
  } finally {
    clearTimeout(timer);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const message = body && typeof body.error === "string" ? body.error : `The server returned HTTP ${res.status}.`;
    throw new ApiError(message, res.status, body);
  }
  return body as T;
}

export const getConfig = () => request<Config>("/api/config");

export const postQueue = (actions: Action[]) =>
  request<QueueView>("/api/queue", { method: "POST", body: JSON.stringify({ actions }) });

export const postDraft = (actions: Action[], poId: string, version: number) =>
  request<{ draft: string; model: string }>("/api/draft-followup", {
    method: "POST",
    body: JSON.stringify({ actions, poId, version }),
    timeoutMs: 40000,
  });
