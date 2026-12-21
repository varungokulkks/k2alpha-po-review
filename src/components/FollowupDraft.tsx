import { useState } from "react";

export type DraftState =
  | { status: "loading"; text: string }
  | { status: "ready"; text: string; model: string }
  | { status: "error"; text: string; message: string };

interface Props {
  poId: string;
  version: number;
  state: DraftState;
  onEdit: (text: string) => void;
}

export default function FollowupDraft({ poId, version, state, onEdit }: Props) {
  const [copied, setCopied] = useState(false);
  const id = `followup-${poId}-${version}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(state.text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="followup" aria-labelledby={`${id}-label`} data-testid="followup">
      {state.status === "loading" && (
        <p className="followup-status" role="status">
          Drafting a follow-up for {poId} v{version}…
        </p>
      )}

      {state.status === "error" && (
        <div className="followup-error" role="alert" data-testid="draft-unavailable">
          <h3>Draft unavailable</h3>
          <p>
            {state.message} Review and approval still work. Write the note yourself below, or choose Draft follow-up to try again.
          </p>
        </div>
      )}

      <label id={`${id}-label`} htmlFor={id} className="followup-label">
        Follow-up note for {poId} v{version}
      </label>
      {state.status === "ready" && (
        <p className="followup-meta">Drafted by {state.model} from this version and the quote. Edit before using it.</p>
      )}
      <textarea
        id={id}
        className="followup-text"
        value={state.text}
        onChange={(e) => onEdit(e.target.value)}
        rows={9}
        placeholder={state.status === "loading" ? "" : "Write what to check and what to do next."}
        disabled={state.status === "loading"}
        data-testid="followup-text"
      />
      {state.status !== "loading" && state.text.trim() !== "" && (
        <button type="button" className="btn btn-quiet" onClick={copy}>
          {copied ? "Copied" : "Copy note"}
        </button>
      )}
    </section>
  );
}
