import type { QueueView } from "./api";
import { RecommendationText, statusLabel } from "./shared";

interface Props {
  queue: QueueView;
  selectedPoId: string | null;
  onOpen: (poId: string) => void;
}

export default function Queue({ queue, selectedPoId, onOpen }: Props) {
  return (
    <nav className="queue" aria-label="PO queue">
      <h2 className="col-heading">
        Queue <span className="count">{queue.records.length} orders</span>
      </h2>
      <ol className="queue-list">
        {queue.records.map((record) => {
          const poId = record.poId;
          const po = record.versions[record.currentVersion];
          const rec = po.recommendation;
          const selected = poId === selectedPoId;
          return (
            <li key={poId}>
              <button
                type="button"
                className={`queue-row${selected ? " is-selected" : ""}`}
                aria-current={selected ? "true" : undefined}
                onClick={() => onOpen(poId)}
                data-testid={`queue-${poId}`}
              >
                <span className="queue-line">
                  <span className="queue-id">{poId}</span>
                  <span className="version-tag">v{record.currentVersion}</span>
                  <span className="queue-source">{po.source === "scan" ? "Scan" : "Digital"}</span>
                </span>
                <span className="queue-line">
                  <RecommendationText rec={rec} />
                </span>
                <span className="queue-line queue-meta">
                  <span className={`status status-${record.status}`}>{statusLabel(record)}</span>
                  {record.correction && (
                    <span className="corrected-tag">
                      Corrected v{record.correction.fromVersion} to v{record.correction.toVersion}
                    </span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
