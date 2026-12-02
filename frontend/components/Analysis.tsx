"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { API, post, STAGES, StageMsg } from "@/lib/api";
import { ago, ist, ms, pct, rupees } from "@/lib/format";
import { notifyChange } from "@/lib/hooks";
import { Panel, SOURCE_LABEL, Tag } from "./ui";
import { STAGE_KIND, STAGE_LABEL, STAGE_VIEW } from "./StageViews";
import RuleChecklist from "./RuleChecklist";

export type Pick =
  | { kind: "scenario"; id: string; symbol: string; headline: string; title?: string; expected?: string; clock: string }
  | { kind: "event"; id: number; symbol: string; headline: string; source: string; published_at: string };

const AGENTS = ["news", "chart", "context", "decision", "critic"];
const RAIL = [...AGENTS, "rulebook", "order"];

export default function Analysis({ pick, onRunning, autorun = false }: { pick: Pick | null; onRunning?: (r: boolean) => void; autorun?: boolean }) {
  const [msgs, setMsgs] = useState<Record<string, StageMsg>>({});
  const [running, setRunning] = useState(false);
  const [decisionId, setDecisionId] = useState<number | null>(null);
  const [rulesDone, setRulesDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => () => esRef.current?.close(), []);
  useEffect(() => { if (!running) { setMsgs({}); setDecisionId(null); setErr(null); } }, [pick?.kind, pick?.id]); // eslint-disable-line
  useEffect(() => onRunning?.(running), [running, onRunning]);

  const run = async () => {
    if (!pick || running) return;
    esRef.current?.close();
    setMsgs({}); setErr(null); setRulesDone(false); setRunning(true); setDecisionId(null);
    try {
      const r = pick.kind === "scenario"
        ? await post<{ decision_id: number }>("/replay/run", { scenario_id: pick.id })
        : await post<{ decision_id: number }>("/pipeline/run", { event_id: pick.id });
      setDecisionId(r.decision_id);
      const es = new EventSource(`${API}/api/pipeline/stream/${r.decision_id}`);
      esRef.current = es;
      let finished = false;
      const onMsg = (e: MessageEvent) => {
        if (!e.data) return;
        const m: StageMsg = JSON.parse(e.data);
        setMsgs((prev) => ({ ...prev, [m.stage]: m }));
        if (m.stage === "done") { finished = true; es.close(); setRunning(false); notifyChange(); }
      };
      [...STAGES, "done", "error"].forEach((s) => es.addEventListener(s, onMsg as EventListener));
      es.onerror = (e: any) => {
        if (e?.data || finished) return;
        es.close(); setRunning(false);
        setErr("Connection lost before the analysis finished. The result is saved in the Journal.");
      };
    } catch (e: any) { setErr(e.message); setRunning(false); }
  };

  const autoRan = useRef(false);
  useEffect(() => {
    if (autorun && pick && !autoRan.current) { autoRan.current = true; run(); }
  }, [autorun, pick]); // eslint-disable-line

  const current = running ? RAIL.find((s) => !msgs[s]) : undefined;
  const failed = msgs.error;
  const rb = msgs.rulebook?.data;
  const done = msgs.done?.data;
  const started = Object.keys(msgs).length > 0 || running;
  const showOutcome = !!done && (rb?.checks?.length ? rulesDone : true);

  return (
    <Panel
      title={
        <span className="flex items-center gap-2">
          <span className="text-ink">AI analysis</span>
          <span className="text-faint">4 agents debate, a rulebook decides</span>
        </span>
      }
      right={pick && (
        <button onClick={run} disabled={running}
          className="h-7 rounded-md bg-accent px-4 text-[12px] font-semibold text-white hover:brightness-110 disabled:opacity-50">
          {running ? "Analysing..." : started ? "Run again" : "Run analysis"}
        </button>
      )}
      bodyClass="p-0"
    >
      {!pick ? (
        <div className="px-4 py-10 text-center text-[12px] text-faint">Select an event from the feed to run the multi-agent analysis.</div>
      ) : (
        <>
          {/* event */}
          <div className="border-b border-line px-4 py-3">
            <div className="mb-1 flex flex-wrap items-center gap-2 text-[11px] text-faint">
              <span className="font-medium text-ink">{pick.symbol}</span>
              {pick.kind === "scenario"
                ? <><Tag tone="accent">recorded scenario</Tag><span>recorded {ist(pick.clock)} IST</span></>
                : <><span>{SOURCE_LABEL[pick.source] ?? pick.source}</span><span>{ist(pick.published_at)} IST · {ago(pick.published_at)}</span></>}
            </div>
            <p className="text-[14px] leading-snug text-ink">{pick.headline}</p>
          </div>

          {/* step tracker */}
          <div className="flex items-start overflow-x-auto border-b border-line px-4 py-3">
            {RAIL.map((s, i) => {
              const m = msgs[s];
              const st = m ? (m.status === "skipped" ? "skipped" : "done") : current === s && !failed ? "running" : "idle";
              return (
                <div key={s} className="flex min-w-[96px] flex-1 items-start">
                  <div className="flex flex-col items-center gap-1.5">
                    <span className={`flex h-5 w-5 items-center justify-center rounded-full border text-[10px]
                      ${st === "done" ? "border-accent bg-accent text-white" : st === "running" ? "breathe border-accent text-accent" : st === "skipped" ? "border-line text-faint" : "border-line text-transparent"}`}>
                      {st === "done" ? "✓" : st === "skipped" ? "-" : ""}
                    </span>
                    <span className={`whitespace-nowrap text-[11px] ${st === "idle" ? "text-faint" : "text-ink"}`}>{STAGE_LABEL[s]}</span>
                    <span className="text-[9px] uppercase tracking-wider text-faint">{STAGE_KIND[s]}</span>
                  </div>
                  {i < RAIL.length - 1 && <div className={`mx-1 mt-2.5 h-px flex-1 ${m ? "bg-accent/60" : "bg-line"}`} />}
                </div>
              );
            })}
          </div>

          {failed && (
            <div className="rise border-b border-line bg-down/5 px-4 py-2.5 text-[12px]">
              <span className="font-medium text-down">Stopped safely, no trade.</span> <span className="text-muted">{failed.data?.reason}</span>
            </div>
          )}
          {err && <div className="border-b border-line px-4 py-2.5 text-[12px] text-down">{err}</div>}

          {started && (
            <div className="grid gap-px bg-line md:grid-cols-2 xl:grid-cols-3">
              {AGENTS.map((s) => {
                const m = msgs[s];
                const View = STAGE_VIEW[s];
                const busy = current === s && !failed;
                return (
                  <div key={s} className={`min-h-[150px] bg-surface p-4 ${busy ? "shimmer" : ""}`}>
                    <div className="mb-2.5 flex items-center justify-between">
                      <span className="text-[12px] font-medium text-ink">{STAGE_LABEL[s]}</span>
                      <span className="text-[10px] text-faint">{m ? (m.status === "skipped" ? "skipped" : "done") : busy ? (s === "chart" ? "computing" : "thinking") : "waiting"}</span>
                    </div>
                    {m ? <div className="rise"><View d={m.data} /></div> : null}
                  </div>
                );
              })}
              <div className="bg-surface p-4">
                {showOutcome ? <Outcome done={done} rb={rb} order={msgs.order?.data} proposed={msgs.decision?.data} decisionId={decisionId} />
                  : <div className="flex h-full items-center justify-center text-[11px] text-faint">{rb ? "Applying rules..." : "Decision pending"}</div>}
              </div>
            </div>
          )}

          {rb && (
            <div className="border-t border-line px-4 py-3">
              <div className="mb-1 flex items-center justify-between text-[11px] text-faint">
                <span><span className="text-ink">Rulebook</span> · {rb.ruleset_version} · deterministic code, no LLM</span>
                {rb.checks?.length > 0 && <span>{rb.checks.filter((c: any) => c.result === "PASS").length}/{rb.checks.length} passed</span>}
              </div>
              {rb.checks?.length
                ? <RuleChecklist checks={rb.checks} onDone={() => setRulesDone(true)} />
                : <p className="py-2 text-[12px] text-faint">No trade was proposed, so there was nothing to check.</p>}
            </div>
          )}
        </>
      )}
    </Panel>
  );
}

const OUTCOME: Record<string, { word: string; cls: string; bar: string }> = {
  APPROVE: { word: "Approved", cls: "text-up", bar: "bg-up" },
  REDUCE: { word: "Approved, reduced", cls: "text-warn", bar: "bg-warn" },
  REJECT: { word: "Rejected", cls: "text-down", bar: "bg-down" },
  NO_TRADE: { word: "No trade", cls: "text-ink", bar: "bg-faint" },
};

function Outcome({ done, rb, order, proposed, decisionId }: any) {
  const base = OUTCOME[done.final] ?? OUTCOME.NO_TRADE;
  const o = order?.status === "QUEUED" ? { ...base, word: `${base.word} · queued` } : base;
  const blockers = (rb?.checks ?? []).filter((c: any) => c.result !== "PASS");
  return (
    <div className="rise flex h-full gap-3">
      <span className={`w-0.5 shrink-0 rounded ${o.bar}`} />
      <div className="min-w-0 flex-1">
        <div className="text-[11px] text-faint">Final decision</div>
        <div className={`text-[20px] font-semibold ${o.cls}`}>{o.word}</div>
        {order?.status === "QUEUED" ? (
          <p className="mt-1 text-[12px] text-muted">
            After-market order: buy {order.symbol} at {pct(order.size_pct, 1)} of equity, fills at the next open
            {order.execute_at && <> (<span className="text-ink">{ist(order.execute_at)} IST</span>)</>} at the opening price.
            Cancelled if it gaps through the stop.
          </p>
        ) : order?.status === "FILLED" ? (
          <p className="mt-1 text-[12px] text-muted">
            Paper {order.side.toLowerCase()} <span className="num text-ink">{order.qty}</span> {order.symbol} at{" "}
            <span className="num text-ink">{rupees(order.fill_price, true)}</span> · {pct(done.approved_size_pct, 1)} of equity
            {proposed?.size_pct_of_equity != null && done.final === "REDUCE" && <> (asked {pct(proposed.size_pct_of_equity, 1)})</>}
          </p>
        ) : (
          <p className="mt-1 text-[12px] text-muted">{done.final === "NO_TRADE" ? done.reason : order?.reason}</p>
        )}
        {blockers.length > 0 && (
          <ul className="mt-2 space-y-0.5 text-[11px]">
            {blockers.slice(0, 3).map((c: any) => (
              <li key={c.id} className={c.result === "FAIL" ? "text-down" : "text-warn"}>{c.id} {c.name}</li>
            ))}
          </ul>
        )}
        <div className="mt-3 flex items-center justify-between text-[11px]">
          <span className="text-faint">{ms(done.total_latency_ms)}</span>
          {decisionId && <Link href={`/decisions/${decisionId}`} className="text-accent hover:underline">Audit trail</Link>}
        </div>
      </div>
    </div>
  );
}
