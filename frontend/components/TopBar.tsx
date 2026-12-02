"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { notifyChange, usePoll, useOnChange } from "@/lib/hooks";
import { post } from "@/lib/api";
import { istClock, rupees } from "@/lib/format";
import { Change } from "./ui";

const NAV = [
  { href: "/", label: "Terminal" },
  { href: "/decisions", label: "Journal" },
  { href: "/portfolio", label: "Portfolio" },
  { href: "/rules", label: "Risk" },
];

export default function TopBar() {
  const path = usePathname();
  const health = usePoll<any>("/health", 15000);
  const wl = usePoll<any>("/market/watchlist", 10000);
  const pf = usePoll<any>("/portfolio", 15000);
  useOnChange(pf.reload);
  useOnChange(health.reload);
  useOnChange(wl.reload);
  const [advancing, setAdvancing] = useState(false);
  const [switching, setSwitching] = useState(false);
  const switchMode = async (m: string) => {
    setSwitching(true);
    try { await post(`/admin/mode?mode=${m}`); window.location.reload(); }
    catch (e: any) { alert(e.message); setSwitching(false); }
  };
  const advance = async (days: number) => {
    setAdvancing(true);
    try { await post(`/sim/advance?days=${days}`); notifyChange(); } finally { setAdvancing(false); }
  };
  const [tick, setTick] = useState(0);
  useEffect(() => { const t = setInterval(() => setTick((x) => x + 1), 1000); return () => clearInterval(t); }, []);

  const h = health.data;
  const mkt = wl.data?.market;
  const clk = h?.clock;
  // live clock ticks every second (tick re-renders); a simulated session shows its fixed clock
  const shown = clk ? (clk.simulated ? clk.market_time : new Date().toISOString()) : null;
  void tick;
  const p = pf.data;
  const ret = p ? (p.equity / p.starting_capital - 1) * 100 : null;

  return (
    <header className="sticky top-0 z-30 flex h-12 items-center gap-6 border-b border-line bg-surface px-4">
      <Link href="/" className="flex items-center gap-2">
        <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden>
          <rect width="20" height="20" rx="5" fill="#4a8cff" />
          <path d="M4 13.5 8 9l3 2.5L16 6" stroke="#fff" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="text-[14px] font-semibold tracking-tight">Stockastic</span>
      </Link>

      <nav className="flex h-full items-stretch gap-1">
        {NAV.map((n) => {
          const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
          return (
            <Link key={n.href} href={n.href}
              className={`flex items-center border-b-2 px-3 text-[13px] ${active ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink"}`}>
              {n.label}
            </Link>
          );
        })}
      </nav>

      {mkt && (
        <div className="hidden items-center gap-5 text-[12px] lg:flex">
          <span className="text-muted">NIFTY 50 <Change v={mkt.nifty_pct_change} className="ml-1" /></span>
          <span className="text-muted">INDIA VIX <span className="num ml-1 text-ink">{mkt.india_vix?.toFixed(2) ?? "-"}</span></span>
          <span className="hidden text-muted xl:inline">FII <span className={`num ml-1 ${(mkt.fii_net_cr ?? 0) >= 0 ? "text-up" : "text-down"}`}>{mkt.fii_net_cr != null ? `${rupees(mkt.fii_net_cr)} cr` : "-"}</span></span>
          <span className="hidden text-muted xl:inline">DII <span className={`num ml-1 ${(mkt.dii_net_cr ?? 0) >= 0 ? "text-up" : "text-down"}`}>{mkt.dii_net_cr != null ? `${rupees(mkt.dii_net_cr)} cr` : "-"}</span></span>
        </div>
      )}

      <div className="ml-auto flex items-center gap-4 text-[12px]">
        {health.error && <span className="text-down">Backend offline</span>}
        {clk && (
          <span className="flex items-center gap-1.5 text-muted" title={clk.simulated ? "Mock data runs on a simulated session clock because the real market is closed" : "Market clock (IST)"}>
            <span className={`h-1.5 w-1.5 rounded-full ${clk.market_open ? "bg-up" : "bg-faint"}`} />
            {clk.simulated ? "Simulated" : clk.market_open ? "Market open" : "Market closed"}
            {!clk.simulated && !clk.market_open && clk.next_open && (
              <span className="text-faint">· opens {new Date(clk.next_open).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", hour: "2-digit", minute: "2-digit", hour12: false })} ·</span>
            )}
            {clk.simulated && <span className="text-ink">{new Date(shown!).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "2-digit", month: "short" })}</span>}
            <span className="num text-ink">{istClock(shown)}</span> IST
          </span>
        )}
        {h?.data_mode === "mock" && (
          <span className="flex items-center overflow-hidden rounded border border-line" title="Market simulator (mock data): move the market forward so open trades resolve">
            <span className="px-2 py-0.5 text-[11px] text-muted">Day +{h.sim_day ?? 0}</span>
            <button onClick={() => advance(1)} disabled={advancing}
              className="border-l border-line px-2 py-0.5 text-[11px] text-accent hover:bg-hover disabled:opacity-50">Next day</button>
            <button onClick={() => advance(5)} disabled={advancing}
              className="border-l border-line px-2 py-0.5 text-[11px] text-accent hover:bg-hover disabled:opacity-50">+5</button>
          </span>
        )}
        {h && (
          <span className="flex overflow-hidden rounded border border-line text-[11px]" title="Live: real NSE data via Upstox. Simulation: synthetic market with a day-by-day simulator. Each keeps its own paper account.">
            {[["live", "Live market"], ["mock", "Simulation"]].map(([m, l]) => (
              <button key={m} disabled={switching || h.data_mode === m} onClick={() => switchMode(m)}
                className={`px-2 py-0.5 ${h.data_mode === m ? (m === "live" ? "bg-up/15 text-up" : "bg-warn/15 text-warn") : "text-faint hover:text-ink"} ${m === "mock" ? "border-l border-line" : ""}`}>
                {l}
              </button>
            ))}
            {h.data_mode === "replay" && <span className="border-l border-line px-2 py-0.5 text-accent">Replay</span>}
          </span>
        )}
        {p && (
          <Link href="/portfolio" className="text-right leading-tight">
            <div className="num text-ink">{rupees(p.equity)}</div>
            <div className="text-[10px] text-faint">paper equity <Change v={ret} /></div>
          </Link>
        )}
      </div>
    </header>
  );
}
