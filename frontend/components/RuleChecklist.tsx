"use client";
import { useEffect, useState } from "react";

type Check = { id: string; name: string; result: "PASS" | "MODIFY" | "FAIL"; reason: string };

const MARK: Record<string, { sym: string; cls: string }> = {
  PASS: { sym: "✓", cls: "text-up" },
  MODIFY: { sym: "!", cls: "text-warn" },
  FAIL: { sym: "✕", cls: "text-down" },
};

export default function RuleChecklist({ checks, animate = true, onDone }: { checks: Check[]; animate?: boolean; onDone?: () => void }) {
  const [shown, setShown] = useState(animate ? 0 : checks.length);

  useEffect(() => {
    if (!animate) { setShown(checks.length); onDone?.(); return; }
    setShown(0);
    let i = 0;
    const t = setInterval(() => {
      i += 1;
      setShown(i);
      if (i >= checks.length) { clearInterval(t); onDone?.(); }
    }, 140);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [checks, animate]);

  return (
    <ol className="grid gap-x-6 md:grid-cols-2">
      {checks.map((c, i) => {
        const m = MARK[c.result];
        const visible = i < shown;
        return (
          <li key={c.id} title={c.reason}
            className={`flex items-start gap-2.5 border-b border-line/60 py-2 transition-opacity duration-200 ${visible ? "opacity-100" : "opacity-20"}`}>
            <span className={`num w-4 shrink-0 text-center text-[13px] font-semibold ${visible ? m.cls : "text-faint"}`}>{visible ? m.sym : "·"}</span>
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline gap-2">
                <span className="num text-[11px] text-faint">{c.id}</span>
                <span className="text-[12px] text-ink">{c.name}</span>
                {visible && c.result !== "PASS" && <span className={`text-[10px] font-semibold ${m.cls}`}>{c.result}</span>}
              </div>
              <div className={`truncate text-[11px] ${visible && c.result !== "PASS" ? "text-muted" : "text-faint"}`}>{c.reason}</div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
