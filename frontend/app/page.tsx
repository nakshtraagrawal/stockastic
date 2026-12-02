"use client";
import dynamic from "next/dynamic";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { api, post } from "@/lib/api";
import { usePoll, useOnChange } from "@/lib/hooks";
import { ago, ist, price } from "@/lib/format";
import { Change, Empty, Panel, SOURCE_LABEL, Tag, Verdict } from "@/components/ui";
import Analysis, { Pick } from "@/components/Analysis";

const PriceChart = dynamic(() => import("@/components/PriceChart"), { ssr: false });

export default function Page() {
  return <Suspense><Terminal /></Suspense>;
}

function Terminal() {
  const params = useSearchParams();
  const router = useRouter();
  const symbol = params.get("s") ?? "INFY";
  const [pick, setPick] = useState<Pick | null>(null);
  const [running, setRunning] = useState(false);
  const [feedTab, setFeedTab] = useState<"stock" | "all" | "scenarios">("scenarios");
  const [range, setRange] = useState(180);
  const [bars, setBars] = useState<any[]>([]);
  const [refreshing, setRefreshing] = useState(false);

  const wl = usePoll<any>("/market/watchlist", 5000);
  const events = usePoll<any[]>("/events?limit=80", 30000);
  const scenarios = usePoll<any[]>("/replay/scenarios");
  useOnChange(events.reload);
  useOnChange(wl.reload);
  const [ver, setVer] = useState(0);
  useOnChange(useCallback(() => setVer((v) => v + 1), []));

  const quote = wl.data?.stocks?.find((x: any) => x.symbol === symbol);

  useEffect(() => {
    api(`/market/candles/${encodeURIComponent(symbol)}?days=${range}`).then(setBars).catch(() => setBars([]));
  }, [symbol, range, ver]);

  useEffect(() => { if (scenarios.data && !scenarios.data.length) setFeedTab("all"); }, [scenarios.data]);

  // deep link: /?scenario=demo_reject[&autorun=1]
  const deepScenario = params.get("scenario");
  useEffect(() => {
    const s = scenarios.data?.find((x) => x.id === deepScenario);
    if (s && !pick) {
      setPick({ kind: "scenario", ...s });
      if (s.symbol !== symbol) router.replace(`/?s=${encodeURIComponent(s.symbol)}&scenario=${s.id}${params.get("autorun") ? "&autorun=1" : ""}`, { scroll: false });
    }
  }, [scenarios.data, deepScenario]); // eslint-disable-line

  // switching stock clears a selection that belongs to another stock
  useEffect(() => { if (!running && pick && pick.symbol !== symbol) setPick(null); }, [symbol]); // eslint-disable-line

  const feed = useMemo(() => {
    const all = events.data ?? [];
    return feedTab === "stock" ? all.filter((e) => e.symbol === symbol) : all;
  }, [events.data, feedTab, symbol]);

  const choose = useCallback((p: Pick) => {
    if (running) return;
    setPick(p);
    if (p.symbol !== symbol) router.push(`/?s=${encodeURIComponent(p.symbol)}`, { scroll: false });
  }, [running, symbol, router]);

  const refresh = async () => {
    setRefreshing(true);
    try { await post("/events/refresh"); events.reload(); } finally { setRefreshing(false); }
  };

  const day = bars.length ? bars[bars.length - 1] : null;

  return (
    <div className="space-y-4">
      {/* instrument header */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-[20px] font-semibold tracking-tight">{symbol}</h1>
            <span className="text-[12px] text-faint">NSE</span>
            {quote && <Tag>{quote.sector}</Tag>}
          </div>
          <div className="text-[12px] text-muted">{quote?.name ?? ""}</div>
        </div>
        <div className="flex items-end gap-6">
          {day && (
            <div className="hidden gap-5 text-[11px] text-faint sm:flex">
              <span>Open <span className="num text-ink">{price(day.open)}</span></span>
              <span>High <span className="num text-ink">{price(day.high)}</span></span>
              <span>Low <span className="num text-ink">{price(day.low)}</span></span>
              <span>Prev close <span className="num text-ink">{price(quote?.prev_close)}</span></span>
            </div>
          )}
          <div className="text-right">
            <div className="num text-[22px] font-semibold leading-none">{price(quote?.ltp)}</div>
            <Change v={quote?.change_pct} className="text-[12px]" />
          </div>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <Panel title="Price chart · daily" bodyClass="p-2"
          right={
            <div className="flex gap-1 text-[11px]">
              {[[90, "3M"], [180, "6M"], [365, "1Y"]].map(([d, l]) => (
                <button key={d} onClick={() => setRange(d as number)}
                  className={`rounded px-2 py-0.5 ${range === d ? "bg-hover text-ink" : "text-faint hover:text-ink"}`}>{l}</button>
              ))}
            </div>
          }>
          {bars.length ? <PriceChart bars={bars} height={330} /> : <div className="h-[330px]"><Empty>Loading chart</Empty></div>}
        </Panel>

        <Panel bodyClass="p-0"
          title={
            <div className="flex gap-3">
              {([["scenarios", "Scenarios"], ["stock", symbol], ["all", "All events"]] as const).map(([k, l]) => (
                <button key={k} onClick={() => setFeedTab(k)}
                  className={`text-[12px] ${feedTab === k ? "text-ink" : "text-faint hover:text-ink"}`}>{l}</button>
              ))}
            </div>
          }
          right={feedTab !== "scenarios" && (
            <button onClick={refresh} disabled={refreshing} className="text-[11px] text-accent hover:underline disabled:opacity-50">
              {refreshing ? "Fetching" : "Refresh"}
            </button>
          )}>
          <div className="h-[346px] overflow-y-auto">
            {feedTab === "scenarios" ? (
              (scenarios.data ?? []).map((s) => (
                <FeedRow key={s.id} active={pick?.kind === "scenario" && pick.id === s.id}
                  onClick={() => choose({ kind: "scenario", ...s })}
                  top={<><span className="font-medium text-ink">{s.symbol}</span><span>recorded run</span></>}
                  right={<Verdict v={s.expected} />} text={s.title} />
              ))
            ) : feed.length ? feed.map((e) => (
              <FeedRow key={e.id} active={pick?.kind === "event" && pick.id === e.id}
                onClick={() => choose({ kind: "event", ...e })}
                top={<><span className="font-medium text-ink">{e.symbol}</span><span>{SOURCE_LABEL[e.source] ?? e.source}</span><span>{ago(e.published_at)}</span></>}
                right={e.status === "processed" ? <span className="text-[10px] text-faint">analysed</span> : null}
                text={e.headline} />
            )) : <Empty>{feedTab === "stock" ? `No recent events for ${symbol}` : "No events yet"}</Empty>}
          </div>
        </Panel>
      </div>

      <Analysis pick={pick} onRunning={setRunning} autorun={!!params.get("autorun") && pick?.kind === "scenario" && pick.id === deepScenario} />
    </div>
  );
}

function FeedRow({ active, onClick, top, right, text }: any) {
  return (
    <button onClick={onClick}
      className={`block w-full border-b border-line/70 border-l-2 px-3 py-2.5 text-left ${active ? "border-l-accent bg-hover" : "border-l-transparent hover:bg-hover"}`}>
      <div className="mb-0.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-[11px] text-faint">{top}</div>
        {right}
      </div>
      <div className="line-clamp-2 text-[12px] leading-snug text-muted">{text}</div>
    </button>
  );
}
