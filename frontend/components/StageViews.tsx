"use client";
import { useState } from "react";
import { Meter, Stat, Tag, label, toneFor } from "./ui";
import { ms, num, pct, price } from "@/lib/format";

function Meta({ m }: { m?: any }) {
  if (!m) return null;
  if (m.model === "recorded" || m.provider === "replay-cache")
    return <div className="mt-3 text-[10px] text-faint">Replayed from a recorded LLM run · {m.prompt_version}</div>;
  return (
    <div className="mt-3 flex flex-wrap gap-x-3 text-[10px] text-faint">
      <span>{m.model}</span><span>{ms(m.latency_ms)}</span><span>{m.prompt_version}</span>
    </div>
  );
}

function Points({ items, title = "Details" }: { items?: string[]; title?: string }) {
  const [open, setOpen] = useState(false);
  if (!items?.length) return null;
  return (
    <div className="mt-2">
      <button onClick={() => setOpen(!open)} className="text-[11px] text-accent hover:underline">
        {open ? "Hide" : title} ({items.length})
      </button>
      {open && (
        <ul className="mt-1.5 space-y-1 text-[12px] leading-relaxed text-muted">
          {items.map((x, i) => <li key={i} className="flex gap-2"><span className="text-faint">-</span>{x}</li>)}
        </ul>
      )}
    </div>
  );
}

function Headline({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-wrap items-center gap-1.5">{children}</div>;
}

export function NewsView({ d }: { d: any }) {
  return (
    <div>
      <Headline>
        <Tag tone={toneFor(d.sentiment)}>{d.sentiment}</Tag>
        <Tag>{label(d.event_type)}</Tag>
        <Tag tone={toneFor(d.source_credibility)}>{label(d.source_credibility)}</Tag>
        {d.likely_priced_in && <Tag tone="warn">priced in</Tag>}
      </Headline>
      <p className="mt-2 line-clamp-3 text-[12px] leading-relaxed text-muted">{d.summary}</p>
      <div className="mt-3 grid grid-cols-2 gap-4">
        <div><div className="mb-1 flex justify-between text-[11px] text-faint"><span>Materiality</span><span className="num">{d.materiality}</span></div><Meter value={d.materiality} /></div>
        <div><div className="mb-1 flex justify-between text-[11px] text-faint"><span>Confidence</span><span className="num">{d.confidence}</span></div><Meter value={d.confidence} /></div>
      </div>
      <Points items={d.key_points} title="Key points" />
      <Meta m={d._meta} />
    </div>
  );
}

export function ChartView({ d }: { d: any }) {
  return (
    <div>
      <Headline>
        <Tag tone={toneFor(d.trend)}>{d.trend}</Tag>
        {d.macd_signal !== "none" && <Tag tone={d.macd_signal === "bullish_cross" ? "up" : "down"}>MACD {label(d.macd_signal)}</Tag>}
        {d.overbought && <Tag tone="down">overbought</Tag>}
        {d.oversold && <Tag tone="warn">oversold</Tag>}
      </Headline>
      <div className="mt-3 grid grid-cols-3 gap-x-3 gap-y-2.5">
        <Stat label="LTP" value={price(d.ltp)} />
        <Stat label="Today" value={pct(d.pct_change_today, 2, true)} tone={(d.pct_change_today ?? 0) >= 0 ? "up" : "down"} />
        <Stat label="RSI 14" value={num(d.rsi_14, 1)} />
        <Stat label="SMA 20 / 50" value={`${num(d.sma_20, 0)} / ${num(d.sma_50, 0)}`} />
        <Stat label="Rel. volume" value={`${num(d.volume_ratio_vs_20d, 2)}x`} />
        <Stat label="ATR 14" value={pct(d.atr_14_pct)} />
      </div>
      <div className="mt-3 text-[10px] text-faint">Deterministic indicators, no LLM</div>
    </div>
  );
}

export function ContextView({ d }: { d: any }) {
  return (
    <div>
      <Headline>
        <Tag tone={toneFor(d.fundamental_view)}>fundamentals {d.fundamental_view}</Tag>
        <Tag tone={toneFor(d.sector_view)}>sector {d.sector_view}</Tag>
        <Tag tone={toneFor(d.macro_view)}>{label(d.macro_view)}</Tag>
      </Headline>
      <p className="mt-2 text-[12px] text-muted">
        Backdrop {d.supports_bullish_case ? <span className="text-up">supports</span> : <span className="text-down">does not support</span>} a new long position.
      </p>
      <div className="mt-3"><div className="mb-1 flex justify-between text-[11px] text-faint"><span>Confidence</span><span className="num">{d.confidence}</span></div><Meter value={d.confidence} /></div>
      <Points items={d.notes} title="Notes" />
      <Meta m={d._meta} />
    </div>
  );
}

export function DecisionView({ d }: { d: any }) {
  const trade = d.action !== "NO_TRADE";
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className={`text-[18px] font-semibold ${d.action === "BUY" ? "text-up" : d.action === "SELL" ? "text-down" : "text-ink"}`}>
          {d.action === "NO_TRADE" ? "No trade" : `${d.action} ${d.symbol}`}
        </span>
        {trade && <span className="num text-[12px] text-muted">confidence {d.confidence}</span>}
      </div>
      {trade && (
        <div className="mt-2.5 grid grid-cols-4 gap-3">
          <Stat label="Size" value={pct(d.size_pct_of_equity, 1)} />
          <Stat label="Stop" value={pct(d.stop_loss_pct, 1)} />
          <Stat label="Target" value={pct(d.target_pct, 1)} />
          <Stat label="Hold" value={`${d.holding_period_days}d`} />
        </div>
      )}
      <p className="mt-2 line-clamp-4 text-[12px] leading-relaxed text-muted">{d.thesis}</p>
      <Points items={d.key_risks} title="Risks" />
      <Meta m={d._meta} />
    </div>
  );
}

export function CriticView({ d }: { d: any }) {
  if (d.skipped) return <p className="text-[12px] text-faint">Not needed: {d.reason?.toLowerCase()}.</p>;
  return (
    <div>
      <Headline>
        <Tag tone={toneFor(d.verdict)}>{d.verdict}</Tag>
        <Tag tone={toneFor(d.severity)}>{d.severity} severity</Tag>
        <span className="num text-[12px] text-muted">suggests {pct(d.suggested_size_pct, 1)}</span>
      </Headline>
      {d.objections?.[0] && <p className="mt-2 line-clamp-3 text-[12px] leading-relaxed text-muted">{d.objections[0]}</p>}
      <Points items={d.objections?.slice(1)} title="More objections" />
      <Meta m={d._meta} />
    </div>
  );
}

export const STAGE_VIEW: Record<string, (p: { d: any }) => React.ReactElement> = {
  news: NewsView, chart: ChartView, context: ContextView, decision: DecisionView, critic: CriticView,
};

export const STAGE_LABEL: Record<string, string> = {
  news: "News Analyst", chart: "Technicals", context: "Context Analyst", decision: "Decision Agent",
  critic: "Risk Critic", rulebook: "Rulebook", order: "Execution",
};

export const STAGE_KIND: Record<string, string> = {
  news: "LLM", chart: "Code", context: "LLM", decision: "LLM", critic: "LLM", rulebook: "Code", order: "Paper",
};
