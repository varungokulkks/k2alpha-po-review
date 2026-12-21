import type { Recommendation, RecordView } from "./api";

/** Timestamp the server uses for events that exist when the app starts. */
const SEED_TIME = "start";

export function formatTime(at: string): string {
  if (at === SEED_TIME) return "At start";
  return new Date(at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
}

export function RecommendationText({ rec }: { rec: Recommendation }) {
  const cls = rec.decision === "auto_clear" ? "rec rec-clear" : "rec rec-review";
  return (
    <span className={cls}>
      <span className="rec-mark" aria-hidden="true">
        {rec.decision === "auto_clear" ? "✓" : "!"}
      </span>
      {rec.label}
    </span>
  );
}

export function statusLabel(record: RecordView): string {
  if (record.status === "approved") return `Approved v${record.approvedVersion}`;
  if (record.status === "in_review") return "In manual review";
  return "Not opened";
}
