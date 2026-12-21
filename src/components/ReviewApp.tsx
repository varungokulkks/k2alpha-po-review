"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { type Action, ApiError, type BlockedAction, type Config, getConfig, postDraft, postQueue, type QueueView } from "./api";
import DeliveryPanel from "./DeliveryPanel";
import type { DraftState } from "./FollowupDraft";
import PoReview, { type Blocked } from "./PoReview";
import Queue from "./Queue";
import RuleComparison from "./RuleComparison";

interface View {
  poId: string;
  version: number;
}

const draftKey = (v: View) => `${v.poId}@v${v.version}`;
const now = () => new Date().toISOString();

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; config: Config };

export default function ReviewApp() {
  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [queue, setQueue] = useState<QueueView | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [blocked, setBlocked] = useState<Blocked | null>(null);
  const [drafts, setDrafts] = useState<Record<string, DraftState>>({});
  const [actionError, setActionError] = useState<string | null>(null);

  // Everything the operator has done since the demo started. The Python server replays it to rebuild the queue.
  const actions = useRef<Action[]>([]);
  // Operator actions run one at a time, in click order.
  const chain = useRef<Promise<void>>(Promise.resolve());
  // Bumped on reset so responses to requests sent before it are ignored.
  const generation = useRef(0);
  const centerRef = useRef<HTMLElement>(null);

  const start = useCallback(async () => {
    setLoad({ status: "loading" });
    const gen = generation.current;
    try {
      const [config, initial] = await Promise.all([getConfig(), postQueue([])]);
      if (gen !== generation.current) return;
      setQueue(initial);
      setLoad({ status: "ready", config });
    } catch (err) {
      if (gen !== generation.current) return;
      const message = err instanceof ApiError ? err.message : "Unexpected error.";
      setLoad({ status: "error", message });
    }
  }, []);

  useEffect(() => {
    void start();
  }, [start]);

  // On narrow screens the review sits below the queue: bring it into view when an order opens.
  useEffect(() => {
    if (!view || !centerRef.current) return;
    if (window.matchMedia("(max-width: 760px)").matches) {
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      centerRef.current.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
    }
  }, [view?.poId, view?.version]); // eslint-disable-line react-hooks/exhaustive-deps

  /** Sends the log plus one new action. The action is kept only if the server accepts it. */
  function act(action: Action, onDone?: (result: QueueView) => void) {
    const gen = generation.current;
    chain.current = chain.current.then(async () => {
      if (gen !== generation.current) return;
      const next = [...actions.current, action];
      try {
        const result = await postQueue(next);
        if (gen !== generation.current) return;
        actions.current = next;
        setQueue(result);
        setActionError(null);
        onDone?.(result);
      } catch (err) {
        if (gen !== generation.current) return;
        setActionError(err instanceof ApiError ? err.message : "Unexpected error.");
      }
    });
  }

  function open(poId: string) {
    act({ type: "open", poId, at: now() }, (result) => {
      setView({ poId, version: result.openedVersion ?? 1 });
      setBlocked(null);
    });
  }

  function simulate(which: "v1" | "v2") {
    act({ type: "deliver", delivery: which, at: now() });
  }

  function approveView() {
    if (!view) return;
    // The approval names the version on screen; the server refuses it if that version is no longer current.
    const viewed = view;
    act({ type: "approve", poId: viewed.poId, version: viewed.version, at: now() }, (result) => {
      setBlocked(result.blocked ? { action: "approve", ...result.blocked } : null);
    });
  }

  function showBlocked(b: BlockedAction) {
    setBlocked({ action: "draft", ...b });
  }

  function draftFollowup() {
    if (!view) return;
    const target = view;
    const key = draftKey(target);
    const gen = generation.current;
    setDrafts((d) => ({ ...d, [key]: { status: "loading", text: "" } }));

    // Wait for earlier clicks, so the server sees the same queue as the screen.
    chain.current = chain.current.then(async () => {
      let next: DraftState;
      try {
        const body = await postDraft(actions.current, target.poId, target.version);
        next = { status: "ready", text: body.draft, model: body.model };
      } catch (err) {
        if (gen !== generation.current) return;
        if (err instanceof ApiError && err.body?.blocked) {
          showBlocked(err.body.blocked);
          setDrafts((d) => {
            const { [key]: _dropped, ...rest } = d;
            return rest;
          });
          return;
        }
        next = { status: "error", text: "", message: err instanceof ApiError ? err.message : "Unexpected error." };
      }
      if (gen !== generation.current) return;
      setDrafts((d) => ({ ...d, [key]: next }));
    });
  }

  function editDraft(text: string) {
    if (!view) return;
    const key = draftKey(view);
    setDrafts((d) => {
      const cur = d[key];
      if (!cur || cur.status === "loading") return d;
      return { ...d, [key]: { ...cur, text } };
    });
  }

  function reset() {
    generation.current += 1;
    const gen = generation.current;
    actions.current = [];
    setView(null);
    setBlocked(null);
    setDrafts({});
    setActionError(null);
    // The screen keeps the old queue until the fresh one arrives, instead of blanking.
    chain.current = postQueue([]).then(
      (fresh) => {
        if (gen === generation.current) setQueue(fresh);
      },
      (err) => {
        if (gen === generation.current) setActionError(err instanceof ApiError ? err.message : "Unexpected error.");
      },
    );
  }

  if (load.status !== "ready" || !queue) {
    return (
      <div className="shell">
        <main className="empty" aria-busy={load.status === "loading"}>
          {load.status === "error" ? (
            <div className="followup-error" role="alert">
              <h3>The review service is unavailable</h3>
              <p>{load.message} The Python API may not be running.</p>
              <button type="button" className="btn btn-secondary" onClick={() => void start()}>
                Try again
              </button>
            </div>
          ) : (
            <p role="status">Loading the queue…</p>
          )}
        </main>
      </div>
    );
  }

  const { config } = load;
  const record = view ? queue.records.find((r) => r.poId === view.poId) : undefined;

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-main">
          <h1>Purchase order review</h1>
          <p className="topbar-quote">
            Every order is checked against approved quote {config.quote.quoteId}: SKU {config.quote.sku}, quantity{" "}
            {config.quote.quantity}, {config.quote.unitPriceDisplay} per unit.
          </p>
        </div>
        <a className="rule-chip" href="#rules" data-testid="active-rule">
          <span className="rule-chip-label">Queue rule</span>
          <span className="rule-chip-name">
            {config.activeRule.id}: {config.activeRule.name}
          </span>
        </a>
      </header>

      {actionError && (
        <div className="followup-error action-error" role="alert" data-testid="action-error">
          <p>
            {actionError} That action was not applied. <button type="button" className="btn btn-quiet" onClick={() => setActionError(null)}>Dismiss</button>
          </p>
        </div>
      )}

      <div className="columns">
        <Queue queue={queue} selectedPoId={view?.poId ?? null} onOpen={open} />

        <main className="center" ref={centerRef}>
          {record && view ? (
            <PoReview
              config={config}
              record={record}
              viewedVersion={view.version}
              blocked={blocked && blocked.poId === view.poId && blocked.viewedVersion === view.version ? blocked : null}
              draft={drafts[draftKey(view)]}
              onApprove={approveView}
              onOpenCurrent={() => open(view.poId)}
              onDraft={draftFollowup}
              onDraftEdit={editDraft}
            />
          ) : (
            <div className="empty">
              <h2>Open an order from the queue</h2>
              <p>Each order is compared field by field with the approved quote, and the queue rule says whether it can auto-clear.</p>
              <p>To see a correction arrive mid-review:</p>
              <ol>
                <li>Open PO-009. It is already in manual review at v1.</li>
                <li>Choose Deliver v2 on the right, without leaving the v1 screen.</li>
                <li>Choose Approve v1. The approval is blocked and shows what changed.</li>
                <li>Open v2, then replay the v1 delivery. The queue keeps one PO-009, at v2.</li>
              </ol>
            </div>
          )}
        </main>

        <aside className="side">
          <DeliveryPanel events={queue.events} onDeliverV2={() => simulate("v2")} onReplayV1={() => simulate("v1")} onReset={reset} />
          <RuleComparison config={config} />
        </aside>
      </div>
    </div>
  );
}
