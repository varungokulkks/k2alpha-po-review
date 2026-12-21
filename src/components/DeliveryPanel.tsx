import type { QueueEvent, QueueEventKind } from "./api";
import { formatTime } from "./shared";

interface Props {
  events: QueueEvent[];
  onDeliverV2: () => void;
  onReplayV1: () => void;
  onReset: () => void;
}

const KIND_LABEL: Record<QueueEventKind, string> = {
  created: "Received",
  new_version: "New version",
  duplicate: "Replay ignored",
  older_version: "Older version kept",
  conflict: "Conflict ignored",
  opened: "Opened",
  approved: "Approved",
  approval_blocked: "Approval blocked",
};

export default function DeliveryPanel({ events, onDeliverV2, onReplayV1, onReset }: Props) {
  // PO-001..PO-008 arrivals are noise for this demo; show PO-009 and every operator action.
  const shown = events
    .filter((e) => e.poId === "PO-009" || e.kind !== "created")
    .slice()
    .reverse();

  return (
    <section className="panel" aria-labelledby="deliveries-title">
      <h2 id="deliveries-title" className="col-heading">
        Simulate deliveries for PO-009
      </h2>
      <p className="panel-text">
        PO-009 v1 (quantity 10) starts in manual review. Send the buyer&apos;s correction while it is open, then replay the original delivery.
      </p>
      <div className="sim-buttons">
        <button type="button" className="btn btn-secondary" onClick={onDeliverV2} data-testid="deliver-v2">
          Deliver v2 (quantity 12)
        </button>
        <button type="button" className="btn btn-secondary" onClick={onReplayV1} data-testid="replay-v1">
          Replay v1 delivery
        </button>
      </div>

      <h3 className="sub-heading">Log</h3>
      <ol className="log" aria-live="polite" data-testid="log">
        {shown.map((e) => (
          <li key={e.seq} className={`log-item log-${e.kind}`}>
            <span className="log-top">
              <span className="log-kind">{KIND_LABEL[e.kind]}</span>
              <time className="log-time">{formatTime(e.at)}</time>
            </span>
            <span className="log-msg">{e.message}</span>
          </li>
        ))}
      </ol>
      <button type="button" className="btn btn-quiet" onClick={onReset} data-testid="reset">
        Reset demo data
      </button>
    </section>
  );
}
