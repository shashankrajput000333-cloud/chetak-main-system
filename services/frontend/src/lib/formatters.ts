const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

const inrFormatterDecimals = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const numberFormatter = new Intl.NumberFormat("en-IN");

const percentFormatter = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** Format as INR without decimals: ₹1,23,456 */
export function formatINR(value: number): string {
  return inrFormatter.format(value);
}

/** Format as INR with 2 decimals: ₹1,23,456.78 */
export function formatINRDecimal(value: number): string {
  return inrFormatterDecimals.format(value);
}

/** Format as Indian number (no currency symbol): 1,23,456 */
export function formatIndianNumber(value: number): string {
  return numberFormatter.format(value);
}

/** Format as percentage: 12.34% */
export function formatPercent(value: number): string {
  return `${percentFormatter.format(value)}%`;
}

/** Format timestamp to IST string */
export function formatIST(
  date: string | number | Date,
  options?: Intl.DateTimeFormatOptions,
): string {
  const d = typeof date === "string" || typeof date === "number" ? new Date(date) : date;
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    ...options,
  });
}

/** Format time only in IST: 10:32:15 */
export function formatISTTime(date: string | number | Date): string {
  return formatIST(date, {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}

/** Format date only in IST: 25 Feb 2026 */
export function formatISTDate(date: string | number | Date): string {
  return formatIST(date, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** Compact number: 1.2L, 3.4Cr */
export function formatCompact(value: number): string {
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (abs >= 1_00_00_000) return `${sign}${(abs / 1_00_00_000).toFixed(1)}Cr`;
  if (abs >= 1_00_000) return `${sign}${(abs / 1_00_000).toFixed(1)}L`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toFixed(0)}`;
}

/** Format P&L with sign prefix: +₹1,234 or -₹567 */
export function formatPnL(value: number): string {
  const prefix = value >= 0 ? "+" : "";
  return `${prefix}${formatINR(value)}`;
}

/** Duration in human-readable: 2h 15m 30s */
export function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}h ${m}m ${s}s`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

/** Time ago: 2m ago, 1h ago */
export function formatTimeAgo(date: string | number | Date): string {
  const d = typeof date === "string" || typeof date === "number" ? new Date(date) : date;
  const seconds = Math.floor((Date.now() - d.getTime()) / 1000);
  if (seconds < 60) return `${seconds}s ago`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}
