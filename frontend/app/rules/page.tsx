"use client";
import { useState } from "react";
import { post } from "@/lib/api";
import { notifyChange, usePoll } from "@/lib/hooks";
import { pct } from "@/lib/format";
import { Empty, Panel, Tag } from "@/components/ui";

function UsagePanel() {
  const { data: u } = usePoll<any>("/usage", 10000);
  if (!u) return null;
  const up = u.apis?.upstox;
  const lim = up?.limits ?? { per_second: 50, per_minute: 500, per_30_minutes: 2000 };
  const llm = Object.entries(u.llm ?? {}) as [string, any][];
  const avg = u.per_model_avg_tokens ?? {};
  return (
    <Panel title="API usage (since backend start)">
      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <div className="mb-2 text-[12px] text-ink">Upstox market data</div>
          {up ? (
            <div className="space-y-2.5">
              <UseBar label="Last minute" v={up.last_minute} max={lim.per_minute} />
              <UseBar label="Last 30 minutes" v={up.last_30_minutes} max={lim.per_30_minutes} />
              <div className="flex justify-between text-[12px]"><span className="text-muted">Last 24 h</span><span className="num">{up.last_24h} calls</span></div>
            </div>
          ) : <p className="text-[12px] text-faint">No Upstox calls yet (mock or replay data).</p>}
        </div>
        <div>
          <div className="mb-2 text-[12px] text-ink">LLM (Groq free tier: 8,000 tokens/min and 1,000 requests/day per model)</div>
          <div className="space-y-2.5">
            <div className="flex justify-between text-[12px]"><span className="text-muted">Pipeline runs today</span>
              <span className="num">{u.pipeline_runs_today} / {u.max_pipeline_runs_per_day}</span></div>
            {llm.map(([m, x]) => (
              <div key={m}>
                <UseBar label={`${m} tokens/min`} v={x.tokens_last_minute} max={8000} />
                <div className="mt-0.5 flex justify-between text-[11px] text-faint">
                  <span>{x.calls_24h} calls · {x.tokens_24h.toLocaleString("en-IN")} tokens (24 h)</span>
                  {avg[m] && <span>avg {avg[m].avg_in + avg[m].avg_out} tokens/call</span>}
                </div>
              </div>
            ))}
            {!llm.length && <p className="text-[12px] text-faint">No LLM calls since start.</p>}
          </div>
        </div>
      </div>
      <p className="mt-4 text-[11px] leading-relaxed text-faint">
        Each analysis costs {u.estimates?.upstox_calls_per_run} Upstox calls and {u.estimates?.llm_calls_per_run} LLM calls
        ({u.estimates?.llm_tokens_per_run}). Quotes are cached for 3 s during market hours and 5 min after the close.
      </p>
    </Panel>
  );
}

function UseBar({ label: l, v, max }: { label: string; v: number; max: number }) {
  const p = Math.min(100, (v / max) * 100);
  return (
    <div>
      <div className="mb-1 flex justify-between text-[12px]"><span className="text-muted">{l}</span>
        <span className="num">{v.toLocaleString("en-IN")} <span className="text-faint">/ {max.toLocaleString("en-IN")}</span></span></div>
      <div className="h-1 rounded-full bg-white/[0.06]"><div className={`h-1 rounded-full ${p > 80 ? "bg-down" : p > 50 ? "bg-warn" : "bg-accent"}`} style={{ width: `${p}%` }} /></div>
    </div>
  );
}

export default function Risk() {
  const rb = usePoll<any>("/rulebook");
  const pf = usePoll<any>("/portfolio", 10000);
  const [busy, setBusy] = useState(false);
  const p = pf.data;
  const cfg = rb.data?.config;

  const act = async (path: string, msg: string) => {
    if (!confirm(msg)) return;
    setBusy(true);
    try { await post(path); } finally { setBusy(false); pf.reload(); notifyChange(); }
  };

  const sectors: Record<string, number> = {};
  (p?.positions ?? []).forEach((x: any) => { sectors[x.sector] = (sectors[x.sector] ?? 0) + x.market_value; });
  const cashPct = p ? (p.cash / p.equity) * 100 : 0;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-[18px] font-semibold">Risk</h1>
        <p className="max-w-3xl text-[12px] text-faint">
          The final say belongs to a deterministic rulebook, not to the AI. Every rule returns pass, modify or fail.
          Any fail rejects the trade, any modify shrinks it, and errors or missing data always end in no trade.
        </p>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0 space-y-4">
        <Panel title={`Rulebook ${rb.data?.ruleset_version ?? ""}`} bodyClass="p-0">
          {!rb.data ? <Empty>Loading</Empty> : (
            <table className="w-full text-[12px]">
              <thead className="text-left text-[11px] text-faint">
                <tr className="border-b border-line"><th className="px-4 py-2 font-normal">ID</th><th className="font-normal">Rule</th><th className="font-normal">Limit</th><th className="px-4 font-normal">Can</th></tr>
              </thead>
              <tbody>
                {rb.data.rules.map((r: any) => (
                  <tr key={r.id} className="border-b border-line/60">
                    <td className="num px-4 py-2.5 text-faint">{r.id}</td>
                    <td>{r.name}</td>
                    <td className="text-muted">{r.param}</td>
                    <td className="space-x-1 px-4">{r.outcome.split(" / ").map((o: string) => <Tag key={o} tone={o === "FAIL" ? "down" : "warn"}>{o.toLowerCase()}</Tag>)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Panel>
        <UsagePanel />
        </div>

        <div className="space-y-4">
          <Panel title="Exposure">
            {p && cfg ? (
              <div className="space-y-3">
                <Gauge label="Cash" value={cashPct} limit={cfg.min_cash_pct} kind="min" />
                <Gauge label="Open positions" value={p.positions.length} limit={cfg.max_open_positions} max={cfg.max_open_positions} unit="" />
                {Object.entries(sectors).map(([s, v]) => (
                  <Gauge key={s} label={`${s} sector`} value={(v / p.equity) * 100} limit={cfg.max_sector_pct} />
                ))}
                {!Object.keys(sectors).length && <p className="text-[11px] text-faint">No sector exposure yet.</p>}
                <div className="flex justify-between border-t border-line pt-2 text-[12px]">
                  <span className="text-muted">Day P&L vs kill level</span>
                  <span className={`num ${p.day_pnl_pct >= 0 ? "text-up" : "text-down"}`}>{pct(p.day_pnl_pct, 2, true)} / {cfg.daily_loss_kill_pct}%</span>
                </div>
              </div>
            ) : <Empty>Loading</Empty>}
          </Panel>

          <Panel title="Controls">
            <div className="space-y-2">
              <div className="flex items-center justify-between text-[12px]">
                <span className="text-muted">Kill switch</span>
                {p?.kill_switch ? <Tag tone="down">engaged</Tag> : <Tag tone="up">off</Tag>}
              </div>
              <button disabled={busy || !p} onClick={() => act(`/admin/kill-switch?on=${!p.kill_switch}`, p.kill_switch ? "Release the kill switch?" : "Engage the kill switch? No new entries will be allowed.")}
                className="w-full rounded-md border border-down/40 py-1.5 text-[12px] text-down hover:bg-down/10 disabled:opacity-50">
                {p?.kill_switch ? "Release kill switch" : "Engage kill switch"}</button>
              <button disabled={busy} onClick={() => act("/admin/flatten", "Close all open paper positions at the current price?")}
                className="w-full rounded-md border border-line py-1.5 text-[12px] hover:bg-hover disabled:opacity-50">Exit all positions</button>
              <button disabled={busy} onClick={() => act("/admin/reset", "Reset the paper account to its starting capital? Positions and orders are cleared.")}
                className="w-full rounded-md border border-line py-1.5 text-[12px] text-muted hover:bg-hover disabled:opacity-50">Reset paper account</button>
              <button disabled={busy} onClick={() => act("/admin/reset?journal=true", "Clear the journal AND reset the paper account? Every recorded analysis, order and position is deleted.")}
                className="w-full rounded-md border border-line py-1.5 text-[12px] text-muted hover:bg-hover disabled:opacity-50">Clear journal and reset account</button>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}

function Gauge({ label, value, limit, max, kind = "max", unit = "%" }: { label: string; value: number; limit: number; max?: number; kind?: "max" | "min"; unit?: string }) {
  const top = max ?? Math.max(limit * 1.5, value, 1);
  const breach = kind === "max" ? value > limit : value < limit;
  return (
    <div>
      <div className="mb-1 flex justify-between text-[12px]">
        <span className="text-muted">{label}</span>
        <span className={`num ${breach ? "text-down" : "text-ink"}`}>{value.toFixed(unit ? 1 : 0)}{unit} <span className="text-faint">/ {kind === "min" ? "min " : ""}{limit}{unit}</span></span>
      </div>
      <div className="relative h-1 rounded-full bg-white/[0.06]">
        <div className={`h-1 rounded-full ${breach ? "bg-down" : "bg-accent"}`} style={{ width: `${Math.min(100, (value / top) * 100)}%` }} />
        <div className="absolute -top-0.5 h-2 w-px bg-muted" style={{ left: `${Math.min(100, (limit / top) * 100)}%` }} />
      </div>
    </div>
  );
}
