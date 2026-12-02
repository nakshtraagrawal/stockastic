import { ReactNode } from "react";

export function Panel({ title, right, children, className = "", bodyClass = "p-4" }: {
  title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; bodyClass?: string;
}) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>
      {(title || right) && (
        <header className="flex h-10 items-center justify-between gap-3 border-b border-line px-4">
          <h3 className="text-[12px] font-medium text-muted">{title}</h3>
          {right}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

const TONES: Record<string, string> = {
  up: "text-up bg-up/10",
  down: "text-down bg-down/10",
  warn: "text-warn bg-warn/10",
  accent: "text-accent bg-accent/10",
  neutral: "text-muted bg-white/[0.04]",
};

export function Tag({ tone = "neutral", children, className = "" }: { tone?: string; children: ReactNode; className?: string }) {
  return (
    <span className={`inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-medium capitalize ${TONES[tone] ?? TONES.neutral} ${className}`}>
      {children}
    </span>
  );
}

export const toneFor = (v?: string | null) => {
  switch ((v ?? "").toLowerCase()) {
    case "approve": case "bullish": case "buy": case "agree": case "pass": case "strong": case "tailwind":
    case "risk_on": case "uptrend": case "official_filing": case "filled": case "low":
      return "up";
    case "reduce": case "modify": case "neutral": case "average": case "sideways": case "medium": case "major_media":
    case "minor_media":
      return "warn";
    case "reject": case "bearish": case "sell": case "fail": case "weak": case "headwind": case "risk_off":
    case "downtrend": case "unverified": case "high": case "error":
      return "down";
    case "no_trade":
      return "accent";
    default:
      return "neutral";
  }
};

export const label = (v?: string | null) => (v ?? "-").replaceAll("_", " ").toLowerCase();

export function Verdict({ v }: { v?: string | null }) {
  return <Tag tone={toneFor(v)} className="uppercase tracking-wide">{label(v)}</Tag>;
}

export function Stat({ label: l, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "up" | "down" }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] text-faint">{l}</div>
      <div className={`num truncate text-[13px] ${tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-ink"}`}>{value}</div>
      {sub && <div className="text-[11px] text-faint">{sub}</div>}
    </div>
  );
}

export function Meter({ value, max = 100 }: { value: number; max?: number }) {
  return (
    <div className="h-1 w-full rounded-full bg-white/[0.06]">
      <div className="h-1 rounded-full bg-accent" style={{ width: `${Math.max(0, Math.min(100, (value / max) * 100))}%` }} />
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="py-10 text-center text-[12px] text-faint">{children}</div>;
}

export function Change({ v, className = "" }: { v?: number | null; className?: string }) {
  if (v == null) return <span className={`num text-faint ${className}`}>-</span>;
  if (Math.abs(v) < 0.005) v = 0;
  return <span className={`num ${v >= 0 ? "text-up" : "text-down"} ${className}`}>{v > 0 ? "+" : ""}{v.toFixed(2)}%</span>;
}

export const SOURCE_LABEL: Record<string, string> = {
  nse_filing: "NSE filing", upstox_news: "News", mock_news: "News (mock)", mock_preset: "Filing (demo)",
};
