const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const n2 = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const z = (x: number, d: number) => (Math.abs(x) < 0.5 * 10 ** -d ? 0 : x); // avoid "-0.00"

export const rupees = (x?: number | null, decimals = false) =>
  x == null ? "-" : (decimals ? inr2 : inr).format(z(x, decimals ? 2 : 0));

export const price = (x?: number | null) => (x == null ? "-" : n2.format(x));

export const pct = (x?: number | null, d = 2, sign = false) => {
  if (x == null) return "-";
  const v = z(x, d);
  return `${sign && v > 0 ? "+" : ""}${v.toFixed(d)}%`;
};

export const num = (x?: number | null, d = 2) => (x == null ? "-" : x.toFixed(d));

export const ist = (iso?: string | null, withDate = true) => {
  if (!iso) return "-";
  return new Date(iso).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    ...(withDate ? { day: "2-digit", month: "short" } : {}),
    hour: "2-digit", minute: "2-digit", hour12: false,
  });
};

export const istClock = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) : "-";

export const ago = (iso?: string | null, now = Date.now()) => {
  if (!iso) return "";
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

export const ms = (x?: number | null) => (x == null ? "-" : x >= 1000 ? `${(x / 1000).toFixed(1)}s` : `${x}ms`);
