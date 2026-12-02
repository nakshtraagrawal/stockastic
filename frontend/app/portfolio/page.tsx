"use client";
import Link from "next/link";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { usePoll, useOnChange } from "@/lib/hooks";
import { ist, pct, price, rupees } from "@/lib/format";
import { Empty, Panel, Tag } from "@/components/ui";

export default function Portfolio() {
  const pf = usePoll<any>("/portfolio", 10000);
  const curve = usePoll<any[]>("/portfolio/equity-curve", 30000);
  useOnChange(pf.reload);
  const p = pf.data;
  if (!p) return <Empty>Loading</Empty>;

  const totalPnl = p.equity - p.starting_capital;
  const data = (curve.data ?? []).map((c) => ({ ...c, label: ist(c.ts) }));

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-[18px] font-semibold">Portfolio</h1>
        <p className="text-[12px] text-faint">Paper account · virtual capital {rupees(p.starting_capital)}</p>
      </div>

      <Panel bodyClass="p-0">
        <div className="grid divide-line sm:grid-cols-2 sm:divide-x lg:grid-cols-4">
          <Summary label="Current value" value={rupees(p.equity)} sub={`Cash ${rupees(p.cash)}`} />
          <Summary label="Total P&L" value={rupees(totalPnl, true)} tone={totalPnl}
            sub={<>{pct((totalPnl / p.starting_capital) * 100, 3, true)} · day {pct(p.day_pnl_pct, 2, true)}</>} />
          <Summary label="P&L before costs" value={rupees(p.pnl_before_costs, true)} tone={p.pnl_before_costs}
            sub="what the trades themselves made" />
          <Summary label="Charges and slippage" value={rupees(-(p.charges_paid + p.slippage_open), true)} tone={-1}
            sub={`Brokerage/taxes ${rupees(p.charges_paid, true)} · slippage ${rupees(p.slippage_open, true)}`} />
        </div>
        {totalPnl < 0 && p.pnl_before_costs >= totalPnl && (
          <div className="border-t border-line px-4 py-2 text-[11px] text-faint">
            A new position starts slightly negative: each fill pays 0.05% slippage and 0.1% charges, as on a real broker.
            The agents control which trades are taken and how much is risked (max 0.10% of equity per trade). They do not guarantee profits.
          </div>
        )}
      </Panel>

      {p.pending_orders?.length > 0 && (
        <Panel title={`After-market orders (${p.pending_orders.filter((x: any) => x.status === "QUEUED").length} queued)`} bodyClass="p-0">
          <table className="w-full text-[12px]">
            <thead className="text-left text-[11px] text-faint">
              <tr className="border-b border-line">
                <th className="px-4 py-2 font-normal">Instrument</th><th className="text-right font-normal">Size</th>
                <th className="text-right font-normal">Ref. price</th><th className="text-right font-normal">Stop / target</th>
                <th className="pl-6 font-normal">Executes</th><th className="px-4 font-normal">Status</th>
              </tr>
            </thead>
            <tbody>
              {p.pending_orders.map((o: any) => (
                <tr key={o.id} className="border-b border-line/60">
                  <td className="px-4 py-2.5">
                    {o.decision_id ? <Link href={`/decisions/${o.decision_id}`} className="font-medium hover:text-accent">{o.symbol}</Link> : o.symbol}
                    <span className="ml-2 text-[11px] text-faint">buy</span>
                  </td>
                  <td className="num text-right">{pct(o.size_pct, 1)}</td>
                  <td className="num text-right">{price(o.ref_price)}</td>
                  <td className="num text-right text-faint">-{o.stop_pct}% / +{o.target_pct ?? "-"}%</td>
                  <td className="num pl-6 text-muted">{o.execute_after ? `${ist(o.execute_after)} IST` : "next open"}</td>
                  <td className="px-4">
                    <Tag tone={o.status === "FILLED" ? "up" : o.status === "CANCELLED" ? "down" : "accent"}>{o.status.toLowerCase()}</Tag>
                    {o.note && <span className="ml-2 text-[11px] text-faint">{o.note}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      <Panel title={`Positions (${p.positions.length})`} bodyClass="p-0">
        {p.positions.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <thead className="text-left text-[11px] text-faint">
                <tr className="border-b border-line">
                  <th className="px-4 py-2 font-normal">Instrument</th><th className="text-right font-normal">Qty</th>
                  <th className="text-right font-normal">Avg. cost</th><th className="text-right font-normal">LTP</th>
                  <th className="text-right font-normal">Stop</th><th className="text-right font-normal">Target</th>
                  <th className="text-right font-normal">Cur. value</th><th className="px-4 text-right font-normal">P&L</th>
                </tr>
              </thead>
              <tbody>
                {p.positions.map((x: any) => {
                  const chg = (x.last_price / x.avg_price - 1) * 100;
                  return (
                    <tr key={x.id} className="border-b border-line/60 hover:bg-hover">
                      <td className="px-4 py-2.5">
                        {x.decision_id ? <Link href={`/decisions/${x.decision_id}`} className="font-medium hover:text-accent">{x.symbol}</Link> : x.symbol}
                        <span className="ml-2 text-[11px] text-faint">{x.sector}</span>
                      </td>
                      <td className="num text-right">{x.qty}</td>
                      <td className="num text-right">{price(x.avg_price)}</td>
                      <td className="num text-right">{price(x.last_price)}</td>
                      <td className="num text-right text-faint">{price(x.stop_price)}</td>
                      <td className="num text-right text-faint">{price(x.target_price)}</td>
                      <td className="num text-right">{rupees(x.market_value)}</td>
                      <td className={`num px-4 text-right ${x.unrealized_pnl >= 0 ? "text-up" : "text-down"}`}>
                        {rupees(x.unrealized_pnl, true)} <span className="text-[11px]">({pct(chg, 2, true)})</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : <Empty>No open positions</Empty>}
      </Panel>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Panel title="Equity">
          <div className="h-56">
            {data.length > 1 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data} margin={{ left: 0, right: 8, top: 4 }}>
                  <defs>
                    <linearGradient id="eq" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#4a8cff" stopOpacity={0.25} />
                      <stop offset="100%" stopColor="#4a8cff" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="label" tick={{ fill: "#5c626d", fontSize: 10 }} tickLine={false} axisLine={false} minTickGap={50} />
                  <YAxis domain={["auto", "auto"]} tick={{ fill: "#5c626d", fontSize: 10 }} tickLine={false} axisLine={false}
                    tickFormatter={(v) => rupees(v)} width={88} />
                  <Tooltip contentStyle={{ background: "#14171c", border: "1px solid #232831", borderRadius: 6, fontSize: 12 }}
                    labelStyle={{ color: "#8b919c" }} formatter={(v: any) => [rupees(v, true), "Equity"]} />
                  <Area type="monotone" dataKey="equity" stroke="#4a8cff" strokeWidth={1.5} fill="url(#eq)" isAnimationActive={false} dot={data.length < 20} />
                </AreaChart>
              </ResponsiveContainer>
            ) : <Empty>Equity is snapshotted every 5 minutes</Empty>}
          </div>
        </Panel>

        <Panel title="Orders" bodyClass="p-0">
          <div className="max-h-[260px] overflow-y-auto">
            {p.orders.length ? (
              <table className="w-full text-[12px]">
                <tbody>
                  {p.orders.map((o: any) => (
                    <tr key={o.id} className="border-b border-line/60">
                      <td className="num px-4 py-2 text-faint">{ist(o.filled_at)}</td>
                      <td><Tag tone={o.side === "BUY" ? "up" : "down"}>{o.side.toLowerCase()}</Tag></td>
                      <td className="font-medium">{o.symbol}</td>
                      <td className="num text-right">{o.qty} @ {price(o.fill_price)}</td>
                      <td className="num px-4 text-right text-faint">{rupees(o.costs, true)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <Empty>No orders yet</Empty>}
          </div>
        </Panel>
      </div>

      {p.closed_positions.length > 0 && (
        <Panel title="Closed positions" bodyClass="p-0">
          <table className="w-full text-[12px]">
            <tbody>
              {p.closed_positions.map((c: any, i: number) => (
                <tr key={i} className="border-b border-line/60">
                  <td className="px-4 py-2 font-medium">{c.symbol}</td>
                  <td><Tag>{c.exit_reason?.toLowerCase().replace("_", " ")}</Tag></td>
                  <td className="num text-right text-muted">{price(c.avg_price)} to {price(c.exit_price)}</td>
                  <td className={`num px-4 text-right ${c.realized_pnl >= 0 ? "text-up" : "text-down"}`}>{rupees(c.realized_pnl, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}
    </div>
  );
}

function Summary({ label, value, sub, tone }: { label: string; value: string; sub?: React.ReactNode; tone?: number }) {
  const cls = tone == null ? "text-ink" : tone >= 0 ? "text-up" : "text-down";
  return (
    <div className="px-4 py-3.5">
      <div className="text-[11px] text-faint">{label}</div>
      <div className={`num mt-0.5 text-[18px] font-semibold ${cls}`}>{value}</div>
      {sub && <div className="mt-0.5 text-[11px] text-faint">{sub}</div>}
    </div>
  );
}
