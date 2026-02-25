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

/** Format price from paisa to rupees with 2 decimal places */
export function paisaToRupees(paisa: number): string {
  return formatINRDecimal(paisa / 100);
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
