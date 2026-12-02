"use client";
import { useEffect, useRef } from "react";
import { ColorType, CrosshairMode, createChart } from "lightweight-charts";

type Bar = { time: string; open: number; high: number; low: number; close: number; volume: number };

const UP = "#1fb57f";
const DOWN = "#ef4f5f";

function sma(bars: Bar[], n: number) {
  const out: { time: string; value: number }[] = [];
  let sum = 0;
  bars.forEach((b, i) => {
    sum += b.close;
    if (i >= n) sum -= bars[i - n].close;
    if (i >= n - 1) out.push({ time: b.time, value: +(sum / n).toFixed(2) });
  });
  return out;
}

export default function PriceChart({ bars, height = 320 }: { bars: Bar[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current || !bars.length) return;
    const chart = createChart(ref.current, {
      height,
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#8b919c", fontSize: 11,
        fontFamily: "Inter, ui-sans-serif, system-ui" },
      grid: { vertLines: { color: "#1b1f26" }, horzLines: { color: "#1b1f26" } },
      rightPriceScale: { borderColor: "#232831" },
      timeScale: { borderColor: "#232831", rightOffset: 4 },
      crosshair: { mode: CrosshairMode.Normal },
      localization: { priceFormatter: (p: number) => p.toLocaleString("en-IN", { maximumFractionDigits: 2 }) },
    });
    const candles = chart.addCandlestickSeries({
      upColor: UP, downColor: DOWN, borderVisible: false, wickUpColor: UP, wickDownColor: DOWN,
    });
    candles.setData(bars as any);
    const vol = chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "" });
    vol.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    vol.setData(bars.map((b) => ({ time: b.time, value: b.volume, color: b.close >= b.open ? "#1fb57f33" : "#ef4f5f33" })) as any);
    const s20 = chart.addLineSeries({ color: "#4a8cff", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    s20.setData(sma(bars, 20) as any);
    const s50 = chart.addLineSeries({ color: "#e5a23b", lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
    s50.setData(sma(bars, 50) as any);
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [bars, height]);

  return (
    <div className="relative">
      <div className="pointer-events-none absolute left-2 top-1 z-10 flex gap-3 text-[11px] text-faint">
        <span><span className="text-accent">-</span> SMA 20</span>
        <span><span className="text-warn">-</span> SMA 50</span>
      </div>
      <div ref={ref} style={{ height }} />
    </div>
  );
}
