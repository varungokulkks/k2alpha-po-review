import type { BlockedAction, Config, RecordView } from "./api";
import FollowupDraft, { type DraftState } from "./FollowupDraft";
import { RecommendationText, statusLabel } from "./shared";

export interface Blocked extends BlockedAction {
  action: "approve" | "draft";
}

interface Props {
  config: Config;
  record: RecordView;
  viewedVersion: number;
  blocked: Blocked | null;
  draft: DraftState | undefined;
  onApprove: () => void;
  onOpenCurrent: () => void;
  onDraft: () => void;
  onDraftEdit: (text: string) => void;
}

export default function PoReview({ config, record, viewedVersion, blocked, draft, onApprove, onOpenCurrent, onDraft, onDraftEdit }: Props) {
  const po = record.versions[viewedVersion];
  const rec = po.recommendation;
  const rule = config.activeRule;
  const stale = viewedVersion !== record.currentVersion;
  const approvedThis = record.status === "approved" && record.approvedVersion === viewedVersion && !stale;

  return (
    <article className="review" aria-labelledby="review-title" data-testid="review">
      <header className="review-head">
        <div>
          <h2 id="review-title" className="po-title">
            {record.poId}
          </h2>
          <p className="po-sub">
            <span className="version-tag version-tag-lg" data-testid="viewed-version">
              Version {viewedVersion}
            </span>
            <span>{po.source === "scan" ? "Scanned order" : "Digital order"}</span>
            <span className={`status status-${record.status}`}>{statusLabel(record)}</span>
          </p>
        </div>
        {stale && (
          <p className="stale-note" role="status">
            v{record.currentVersion} has arrived since you opened v{viewedVersion}.
          </p>
        )}
      </header>

      <table className="ledger" aria-label={`${record.poId} v${viewedVersion} compared with quote ${config.quote.quoteId}`}>
        <thead>
          <tr>
            <th scope="col" className="ledger-field">
              <span className="sr-only">Field</span>
            </th>
            <th scope="col">
              Approved quote<span className="hide-sm"> {config.quote.quoteId}</span>
            </th>
            <th scope="col">
              {record.poId} v{viewedVersion}
            </th>
            <th scope="col" className="ledger-result">
              Result
            </th>
          </tr>
        </thead>
        <tbody>
          {po.checks.map((c) => (
            <tr key={c.field} className={c.match ? "" : "is-mismatch"}>
              <th scope="row" className="ledger-field">
                {c.field === "unitPrice" ? "Unit price (extracted)" : c.label}
              </th>
              <td className="num">{c.quoteDisplay}</td>
              <td className="num">
                <span className={c.match ? "" : "circled"}>{c.poDisplay}</span>
                {c.field === "unitPrice" && (
                  <span className={`confidence${po.lowConfidence ? " is-low" : ""}`}>
                    read at {po.confidenceDisplay} confidence
                    {po.lowConfidence && <strong> (low)</strong>}
                  </span>
                )}
              </td>
              <td className="ledger-result">{c.match ? <span className="match">Matches</span> : <span className="mismatch">Differs</span>}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <section className={`verdict verdict-${rec.decision}`} aria-label="Rule recommendation">
        <div className="verdict-head">
          <RecommendationText rec={rec} />
          <span className="verdict-rule">
            by rule {rule.id}, {rule.name.toLowerCase()}
          </span>
        </div>
        <ul className="reasons" data-testid="reasons">
          {rec.reasons.map((r) => (
            <li key={r.code}>{r.text}</li>
          ))}
        </ul>
        {po.lowConfidence && (
          <p className="hint">
            Price confidence is below {config.lowConfidenceThreshold}. Check the unit price on the original scan before contacting the buyer.
          </p>
        )}
      </section>

      {blocked && (
        <section className="blocked" role="alert" data-testid="blocked">
          <h3>{blocked.action === "approve" ? "Approval blocked" : "Draft blocked"}</h3>
          <p>
            {blocked.poId} changed to v{blocked.currentVersion} while you were reviewing v{blocked.viewedVersion}.{" "}
            {blocked.action === "approve" ? `v${blocked.viewedVersion} was not approved.` : "Draft the follow-up from the current version."}
          </p>
          <table className="diff" aria-label="What changed">
            <thead>
              <tr>
                <th scope="col">Field</th>
                <th scope="col">v{blocked.viewedVersion}</th>
                <th scope="col">v{blocked.currentVersion}</th>
              </tr>
            </thead>
            <tbody>
              {blocked.changes.map((c) => (
                <tr key={c.field}>
                  <th scope="row">{c.label}</th>
                  <td className="num">{c.from}</td>
                  <td className="num">
                    <span className="circled circled-draw">{c.to}</span>
                  </td>
                </tr>
              ))}
              {blocked.before.label !== blocked.after.label && (
                <tr>
                  <th scope="row">Recommendation</th>
                  <td>{blocked.before.label}</td>
                  <td>
                    <span className="circled circled-draw">{blocked.after.label}</span>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
          <button type="button" className="btn btn-primary" onClick={onOpenCurrent} data-testid="open-current">
            Open v{blocked.currentVersion}
          </button>
        </section>
      )}

      {blocked ? null : approvedThis ? (
        <p className="approved-stamp" data-testid="approved">
          Approved v{record.approvedVersion}
        </p>
      ) : (
        <div className="actions">
          <button type="button" className="btn btn-primary" onClick={onApprove} data-testid="approve">
            Approve v{viewedVersion}
          </button>
          {rec.decision === "review" && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={onDraft}
              disabled={draft?.status === "loading"}
              data-testid="draft"
            >
              {draft?.status === "loading" ? "Drafting…" : draft?.status === "ready" ? "Redraft follow-up" : "Draft follow-up"}
            </button>
          )}
        </div>
      )}

      {rec.decision === "review" && draft && (
        <FollowupDraft poId={record.poId} version={viewedVersion} state={draft} onEdit={onDraftEdit} />
      )}
    </article>
  );
}
