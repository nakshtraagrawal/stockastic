"use client";
import Link from "next/link";
import { useSearchParams, usePathname } from "next/navigation";
import { useState } from "react";
import { useOnChange, usePoll } from "@/lib/hooks";
import { price } from "@/lib/format";
import { Change } from "./ui";

export default function Watchlist() {
  const wl = usePoll<any>("/market/watchlist", 5000);
  useOnChange(wl.reload);
  const params = useSearchParams();
  const path = usePathname();
  const active = path === "/" ? params.get("s") : null;
  const [q, setQ] = useState("");
  const rows = (wl.data?.stocks ?? []).filter((r: any) =>
    !q || r.symbol.toLowerCase().includes(q.toLowerCase()) || r.name.toLowerCase().includes(q.toLowerCase()));

  return (
    <aside className="flex w-[280px] shrink-0 flex-col border-r border-line bg-surface">
      <div className="border-b border-line p-3">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search NSE universe"
          className="w-full rounded-md border border-line bg-bg px-3 py-1.5 text-[12px] text-ink placeholder:text-faint focus:border-accent focus:outline-none" />
      </div>
      <div className="flex items-center justify-between px-3 py-2 text-[11px] text-faint">
        <span>Watchlist · {rows.length}</span><span>LTP</span>
      </div>
      <div className="flex-1 overflow-y-auto">
        {rows.map((r: any) => (
          <Link key={r.symbol} href={`/?s=${encodeURIComponent(r.symbol)}`}
            className={`flex items-center justify-between gap-2 border-l-2 px-3 py-2 ${active === r.symbol ? "border-accent bg-hover" : "border-transparent hover:bg-hover"}`}>
            <div className="min-w-0">
              <div className={`text-[13px] ${r.change_pct != null && r.change_pct < 0 ? "text-down" : "text-ink"}`}>{r.symbol}</div>
              <div className="truncate text-[11px] text-faint">{r.name}</div>
            </div>
            <div className="text-right">
              <div className="num text-[13px]">{price(r.ltp)}</div>
              <Change v={r.change_pct} className="text-[11px]" />
            </div>
          </Link>
        ))}
        {wl.error && <div className="p-3 text-[12px] text-down">Prices unavailable</div>}
      </div>
      <div className="border-t border-line px-3 py-2 text-[10px] leading-relaxed text-faint">
        Paper trading only. Virtual capital, simulated fills. No real orders are ever placed.
      </div>
    </aside>
  );
}
