"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { api, post } from "@/lib/api";
import { ist, ms, pct, rupees } from "@/lib/format";
import { Empty, Panel, SOURCE_LABEL, Stat, Tag, Verdict } from "@/components/ui";
import { STAGE_KIND, STAGE_LABEL, STAGE_VIEW } from "@/components/StageViews";
import RuleChecklist from "@/components/RuleChecklist";

const STEPS = ["news", "chart", "context", "decision", "critic"];

function OutcomePanel({ o, final, symbol }: { o: any; final: string; symbol: string }) {
  const tone = (v: number) => (v >= 0 ? "up" : "down") as "up" | "down";
  const eff = o.rulebook_effect;
  return (
    <Panel title="Outcome so far">
      <div className="grid grid-cols-2 gap-3">
        <Stat label={`${symbol} since decision`} value={pct(o.return_pct, 2, true)} tone={tone(o.return_pct)}
          sub={`${rupees(o.entry_price, true)} to ${rupees(o.price_now, true)}`} />
        {o.position ? (
          <Stat label={`Paper trade (${o.position.status})`} value={`${o.position.pnl >= 0 ? "+" : ""}${rupees(o.position.pnl, true)}`}
            tone={tone(o.position.pnl)} sub={o.position.exit_reason ? `exit: ${o.position.exit_reason.toLowerCase().replace("_", " ")}` : `${pct(o.chosen_size_pct, 1)} of equity`} />
        ) : <Stat label="Paper trade" value="none" sub="no order placed" />}
        <Stat label={`AI's original ${pct(o.proposed_size_pct, 1)}`} value={`${o.proposed_pnl >= 0 ? "+" : ""}${rupees(o.proposed_pnl, true)}`} tone={tone(o.proposed_pnl)} sub="if the AI had its way" />
        <Stat label="Rulebook effect" value={`${eff >= 0 ? "+" : ""}${rupees(eff, true)}`} tone={tone(eff)}
          sub={Math.abs(eff) < 1 ? "same as the AI" : eff > 0 ? (final === "REJECT" ? "loss avoided by blocking" : "loss reduced by sizing") : "upside given up for safety"} />
      </div>
      <p className="mt-3 text-[10px] text-faint">Marked at the current price, before charges. Mock mode prices follow a simulated market.</p>
    </Panel>
  );
}

export default function AuditTrail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [explaining, setExplaining] = useState(false);

  useEffect(() => { api(`/decisions/${id}`).then(setD).catch((e) => setErr(e.message)); }, [id]);

  const explain = async () => {
    setExplaining(true); setErr(null);
    try { const r = await post(`/decisions/${id}/explain`); setD((x: any) => ({ ...x, explanation: r.explanation })); }
    catch (e: any) { setErr(e.message); }
    setExplaining(false);
  };

  if (err && !d) return <Empty>{err}</Empty>;
  if (!d) return <Empty>Loading</Empty>;
  const ev = d.event ?? {};
  const agents = Object.fromEntries((d.agents ?? []).map((a: any) => [a.agent, a]));
  const evid = d.evidence ?? {};
  const mc = evid.market_context;

  return (
    <div className="space-y-4">
      <div className="text-[12px] text-faint"><Link href="/decisions" className="hover:text-ink">Journal</Link> / Analysis #{d.id}</div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="min-w-0 space-y-4">
          <Panel bodyClass="p-4">
            <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[11px] text-faint">
              <span className="font-medium text-ink">{d.symbol}</span>
              <span>{SOURCE_LABEL[ev.source] ?? ev.source}</span>
              <span>published {ist(ev.published_at)} IST</span>
              {d.mode === "replay" && <Tag tone="accent">recorded scenario</Tag>}
            </div>
            <h1 className="text-[16px] font-medium leading-snug">{ev.headline}</h1>
            {ev.body && <p className="mt-2 text-[12px] leading-relaxed text-muted">{ev.body}</p>}
          </Panel>

          {/* timeline */}
          <Panel title="How the decision was made" bodyClass="px-4 py-2">
            <ol>
              {STEPS.map((s, i) => {
                const View = STAGE_VIEW[s];
                const a = agents[s];
                const data = s === "chart" ? evid.chart : a?.output && { ...a.output, _meta: { model: a.model, latency_ms: a.latency_ms, prompt_version: a.prompt_version } };
                return (
                  <li key={s} className="relative flex gap-4 py-3">
                    <div className="flex flex-col items-center">
                      <span className={`mt-0.5 h-2.5 w-2.5 rounded-full ${data ? "bg-accent" : "bg-line"}`} />
                      {i < STEPS.length - 1 && <span className="mt-1 w-px flex-1 bg-line" />}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="mb-2 flex items-center gap-2">
                        <span className="text-[13px] font-medium">{STAGE_LABEL[s]}</span>
                        <span className="text-[9px] uppercase tracking-wider text-faint">{STAGE_KIND[s]}</span>
                      </div>
                      {a?.error && <p className="mb-2 text-[12px] text-down">{a.error}</p>}
                      {data ? <View d={data} /> : <p className="text-[12px] text-faint">{s === "critic" && d.proposed?.action === "NO_TRADE" ? "Not needed: no trade was proposed." : "Not reached"}</p>}
                    </div>
                  </li>
                );
              })}
            </ol>
          </Panel>

          <Panel title={`Rulebook · ${d.ruleset_version ?? "not evaluated"}`}>
            {d.rulebook?.checks?.length ? <RuleChecklist checks={d.rulebook.checks} animate={false} />
              : <p className="text-[12px] text-faint">{d.reason ?? "No rules evaluated"}</p>}
          </Panel>
        </div>

        {/* right rail */}
        <div className="space-y-4">
          <Panel bodyClass="p-4">
            <div className="text-[11px] text-faint">Final decision</div>
            <div className={`text-[24px] font-semibold ${d.final === "APPROVE" ? "text-up" : d.final === "REDUCE" ? "text-warn" : d.final === "REJECT" ? "text-down" : "text-ink"}`}>
              {{ APPROVE: "Approved", REDUCE: "Approved, reduced", REJECT: "Rejected", NO_TRADE: "No trade" }[d.final as string] ?? d.final}
            </div>
            <p className="mt-1 text-[12px] text-muted">{d.approved_size_pct ? `${pct(d.approved_size_pct, 1)} of equity` : d.reason}</p>
            <div className="mt-3 grid grid-cols-2 gap-3 border-t border-line pt-3">
              <Stat label="Analysed" value={`${ist(d.created_at)}`} />
              <Stat label="Time taken" value={ms(d.total_latency_ms)} />
            </div>
          </Panel>

          {d.outcome && <OutcomePanel o={d.outcome} final={d.final} symbol={d.symbol} />}

          <Panel title="Plain-English summary" right={!d.explanation && (
            <button onClick={explain} disabled={explaining} className="text-[11px] text-accent hover:underline disabled:opacity-50">
              {explaining ? "Writing" : "Generate"}</button>)}>
            {d.explanation ? <p className="text-[12px] leading-relaxed text-muted">{d.explanation}</p>
              : <p className="text-[12px] text-faint">One extra LLM call turns this audit trail into a short explanation.{err && <span className="block text-down">{err}</span>}</p>}
          </Panel>

          <Panel title="Execution">
            {d.orders?.length ? d.orders.map((o: any, i: number) => (
              <div key={i} className="grid grid-cols-2 gap-3">
                <Stat label="Order" value={<span className={o.side === "BUY" ? "text-up" : "text-down"}>{o.side} {o.symbol}</span>} />
                <Stat label="Quantity" value={o.qty} />
                <Stat label="Fill price" value={rupees(o.fill_price, true)} />
                <Stat label="Charges" value={rupees(o.costs, true)} />
              </div>
            )) : <p className="text-[12px] text-faint">No order was placed.</p>}
          </Panel>

          {d.whatif?.length > 0 && (
            <Panel title="What-if (next trading day)">
              <table className="w-full text-[12px]">
                <tbody>
                  {d.whatif.map((w: any) => (
                    <tr key={w.branch} className="border-b border-line/60 last:border-0">
                      <td className="py-1.5 capitalize text-muted">{w.branch.replace("_", " ")}</td>
                      <td className="num text-right">{pct(w.size_pct, 1)}</td>
                      <td className={`num text-right ${w.pnl_1d_inr == null || Math.abs(w.pnl_1d_inr) < 0.5 ? "text-faint" : w.pnl_1d_inr >= 0 ? "text-up" : "text-down"}`}>
                        {w.pnl_1d_inr != null ? `${w.pnl_1d_inr > 0 ? "+" : ""}${rupees(w.pnl_1d_inr)}` : w.status.toLowerCase().replace("_", " ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}

          {mc && (
            <Panel title="Market backdrop at the time">
              <div className="grid grid-cols-2 gap-3">
                <Stat label="FII net" value={mc.fii_net_cr != null ? `${rupees(mc.fii_net_cr)} cr` : "-"} tone={(mc.fii_net_cr ?? 0) >= 0 ? "up" : "down"} />
                <Stat label="DII net" value={mc.dii_net_cr != null ? `${rupees(mc.dii_net_cr)} cr` : "-"} tone={(mc.dii_net_cr ?? 0) >= 0 ? "up" : "down"} />
                <Stat label="India VIX" value={mc.india_vix ?? "-"} />
                <Stat label="Nifty 50" value={pct(mc.nifty_pct_change, 2, true)} tone={(mc.nifty_pct_change ?? 0) >= 0 ? "up" : "down"} />
              </div>
              {evid.key_ratios && (
                <table className="mt-3 w-full text-[12px]">
                  <thead className="text-[11px] text-faint"><tr><th className="text-left font-normal">Ratio</th><th className="text-right font-normal">Company</th><th className="text-right font-normal">Sector</th></tr></thead>
                  <tbody>
                    {Object.entries(evid.key_ratios).map(([k, v]: any) => (
                      <tr key={k}><td className="py-0.5 text-muted">{k}</td><td className="num text-right">{v.company_value}</td><td className="num text-right text-faint">{v.sector_value}</td></tr>
                    ))}
                  </tbody>
                </table>
              )}
            </Panel>
          )}

          <Panel title="Model usage">
            <table className="w-full text-[12px]">
              <tbody>
                {(d.agents ?? []).map((a: any) => (
                  <tr key={a.agent} className="border-b border-line/60 last:border-0">
                    <td className="py-1.5 text-muted">{STAGE_LABEL[a.agent] ?? a.agent}</td>
                    <td className="text-right text-[11px] text-faint">{a.model}</td>
                    <td className="num text-right">{ms(a.latency_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </div>
      </div>
    </div>
  );
}
