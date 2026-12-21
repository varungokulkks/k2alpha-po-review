import { Fragment } from "react";
import type { Config, Ratio, RuleEvaluation } from "./api";

interface Props {
  config: Config;
}

function Cell({ r }: { r: Ratio }) {
  if (r.value === null) {
    return (
      <td className="num metric" title={`Denominator is zero (${r.numerator}/${r.denominator})`}>
        <span className="metric-main">N/A</span>
        <span className="metric-sub">no auto-clears</span>
      </td>
    );
  }
  return (
    <td className="num metric">
      <span className="metric-main">
        {r.numerator}/{r.denominator}
      </span>
      <span className="metric-sub">{r.display}</span>
    </td>
  );
}

const decisionText = (d: "auto_clear" | "review") => (d === "auto_clear" ? "Clear" : "Review");

export default function RuleComparison({ config }: Props) {
  const { evaluations, verifiedNotes } = config;
  const activeId = config.activeRule.id;
  const rulesById = Object.fromEntries(config.rules.map((r) => [r.id, r]));
  const ids = evaluations.map((e) => e.ruleId);
  const head = (id: string) => (
    <th scope="col" key={id} className={id === activeId ? "is-active" : ""}>
      {id}
      {id === activeId && <span className="in-use">In use</span>}
    </th>
  );
  const rows: { group: string; label: string; pick: (e: RuleEvaluation) => Ratio }[] = [
    { group: "All 8 orders", label: "Auto-clears / total", pick: (e) => e.overall.clearRate },
    { group: "All 8 orders", label: "Incorrect clears / auto-clears", pick: (e) => e.overall.incorrectClearRate },
    { group: "Scans (4)", label: "Auto-clears / total", pick: (e) => e.scans.clearRate },
    { group: "Scans (4)", label: "Incorrect clears / auto-clears", pick: (e) => e.scans.incorrectClearRate },
  ];

  return (
    <section className="panel" id="rules" aria-labelledby="rules-title" data-testid="rule-comparison">
      <h2 id="rules-title" className="col-heading">
        Auto-clear rules on PO-001 to PO-008
      </h2>
      <dl className="rule-defs">
        {ids.map((id) => (
          <div key={id} className={id === activeId ? "is-active" : ""}>
            <dt>
              {id}: {rulesById[id].name}
            </dt>
            <dd>{rulesById[id].description}</dd>
          </div>
        ))}
      </dl>

      <table className="metrics">
        <thead>
          <tr>
            <th scope="col">
              <span className="sr-only">Metric</span>
            </th>
            {ids.map(head)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <Fragment key={`${row.group}-${row.label}`}>
              {(i === 0 || rows[i - 1].group !== row.group) && (
                <tr className="metrics-group">
                  <th scope="rowgroup" colSpan={ids.length + 1}>
                    {row.group}
                  </th>
                </tr>
              )}
              <tr>
                <th scope="row">{row.label}</th>
                {evaluations.map((e) => (
                  <Cell key={e.ruleId} r={row.pick(e)} />
                ))}
              </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
      <p className="panel-note">
        A clear is incorrect when the verified outcome is Review. Verified outcomes are used only to score these results, never as a rule input.
      </p>

      <div className="why">
        <h3 className="sub-heading">Why the queue uses {activeId}</h3>
        <p>
          R1&apos;s only incorrect clear is a scan: PO-006 was extracted as ₹1,300 at 0.98 confidence, but the real price was ₹1,800. A wrongly cleared order
          commits us to terms nobody checked, while an extra review costs a few minutes, so R2 sends every scan to a person. Digital orders clear the same
          under both rules.
        </p>
        <p>
          A confidence cutoff would not fix this: PO-006 was wrong at 0.98 and PO-007 was right at 0.62. Eight orders is a small sample, so the scan rule
          should be revisited once there is more verified data.
        </p>
      </div>

      <details className="breakdown">
        <summary>Per-order decisions</summary>
        <table className="breakdown-table">
          <thead>
            <tr>
              <th scope="col">PO</th>
              <th scope="col">Source</th>
              {ids.map((id) => (
                <th scope="col" key={id}>
                  {id}
                </th>
              ))}
              <th scope="col">Verified</th>
            </tr>
          </thead>
          <tbody>
            {evaluations[0].rows.map((row, i) => (
              <tr key={row.poId}>
                <th scope="row" title={verifiedNotes[row.poId]}>
                  {row.poId}
                </th>
                <td>{row.source === "scan" ? "Scan" : "Digital"}</td>
                {evaluations.map((e) => {
                  const r = e.rows[i];
                  return (
                    <td key={e.ruleId} className={r.incorrectClear ? "incorrect" : ""}>
                      {r.incorrectClear ? <span className="circled">Clear</span> : decisionText(r.decision)}
                    </td>
                  );
                })}
                <td>{row.verified === "clear" ? "Clear" : "Review"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="panel-note">Circled: cleared by the rule, but the verified outcome is Review.</p>
      </details>
    </section>
  );
}
