"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { ist, ms, pct, rupees } from "@/lib/format";
import { Empty, Panel, Verdict } from "@/components/ui";

const FILTERS = ["ALL", "APPROVE", "REDUCE", "REJECT", "NO_TRADE"];

/** Executed trade => its paper P&L. Blocked trade => the loss avoided (or gain missed) at the AI's proposed size. */
function Outcome({ o }: { o?: any }) {
  if (!o) return <span className="text-faint">-</span>;
  if (o.position) {
    const v = o.position.pnl;
    return (
      <span className={`num ${v >= 0 ? "text-up" : "text-down"}`}>
        {v >= 0 ? "+" : ""}{rupees(v)}
        <span className="ml-1 text-[11px] text-faint">{o.position.status === "closed" ? (o.position.exit_reason ?? "closed").toLowerCase().replace("_", " ") : "open"}</span>
      </span>
    );
  }
  if (o.proposed_size_pct > 0 && o.chosen_size_pct === 0) {
    const v = o.proposed_pnl;
    if (Math.abs(v) < 1) return <span className="text-faint">flat</span>;
    return v < 0
      ? <span className="num text-up">avoided {rupees(-v)}</span>
      : <span className="num text-faint">missed {rupees(v)}</span>;
  }
  return <span className="text-faint">-</span>;
}

export default function Journal() {
  const { data } = usePoll<any[]>("/decisions", 10000);
  const [filter, setFilter] = useState("ALL");
  const router = useRouter();
  const rows = (data ?? []).filter((r) => filter === "ALL" || r.final === filter);
  const count = (f: string) => (data ?? []).filter((r) => f === "ALL" || r.final === f).length;

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-[18px] font-semibold">Journal</h1>
        <p className="text-[12px] text-faint">Every analysis is recorded, including the trades the system chose not to take.</p>
      </div>
      <Panel bodyClass="p-0"
        title={
          <div className="flex gap-4">
            {FILTERS.map((f) => (
              <button key={f} onClick={() => setFilter(f)} className={`text-[12px] capitalize ${filter === f ? "text-ink" : "text-faint hover:text-ink"}`}>
                {f === "ALL" ? "All" : f.replace("_", " ").toLowerCase()} <span className="num text-faint">{count(f)}</span>
              </button>
            ))}
          </div>
        }>
        {data === null ? <Empty>Loading</Empty> : !rows.length ? <Empty>No analyses yet. Run one from the Terminal.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <thead className="text-left text-[11px] text-faint">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-normal">Time (IST)</th><th className="font-normal">Instrument</th>
                  <th className="font-normal">Event</th><th className="font-normal">AI proposal</th>
                  <th className="font-normal">Decision</th><th className="text-right font-normal">Size</th>
                  <th className="pl-4 text-right font-normal">Outcome</th>
                  <th className="text-right font-normal">Source</th><th className="px-4 text-right font-normal">Time taken</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id} onClick={() => router.push(`/decisions/${r.id}`)} className="cursor-pointer border-b border-line/60 hover:bg-hover">
                    <td className="num whitespace-nowrap px-4 py-2.5 text-muted">{ist(r.created_at)}</td>
                    <td className="font-medium">{r.symbol}</td>
                    <td className="max-w-[380px] pr-4"><div className="line-clamp-1 text-muted">{r.headline}</div></td>
                    <td className="whitespace-nowrap text-muted">
                      {r.proposed_action === "BUY" ? <><span className="text-up">Buy</span> {pct(r.proposed_size_pct, 1)}</> : r.proposed_action === "SELL" ? <span className="text-down">Sell</span> : r.proposed_action ? "No trade" : "-"}
                    </td>
                    <td><Verdict v={r.final} /></td>
                    <td className="num text-right">{r.approved_size_pct ? pct(r.approved_size_pct, 1) : "-"}</td>
                    <td className="whitespace-nowrap pl-4 text-right"><Outcome o={r.outcome} /></td>
                    <td className="text-right text-faint">{r.mode === "replay" ? "recorded" : r.mode}</td>
                    <td className="num px-4 text-right text-faint">{ms(r.total_latency_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
