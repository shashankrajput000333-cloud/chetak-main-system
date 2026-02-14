/**
 * Convert paisa to rupees
 * @param paisa - Amount in paisa (1 rupee = 100 paisa)
 * @returns Amount in rupees
 */
export function paisaToRupee(paisa: number): number {
  return paisa / 100;
}

/**
 * Convert rupees to paisa
 * @param rupee - Amount in rupees
 * @returns Amount in paisa
 */
export function rupeeToPaisa(rupee: number): number {
  return rupee * 100;
}

/**
 * Format paisa amount as INR currency string
 * @param paisa - Amount in paisa
 * @returns Formatted string like ₹1,234.56
 */
export function formatINR(paisa: number): string {
  const rupees = paisaToRupee(paisa);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(rupees);
}

/**
 * Calculate and format the change between two values
 * @param current - Current value in paisa
 * @param previous - Previous value in paisa
 * @returns Object with formatted value, isPositive flag, and percentage string
 */
export function formatChange(
  current: number,
  previous: number
): { value: string; isPositive: boolean; percentage: string } {
  if (previous === 0) {
    return { value: "—", isPositive: false, percentage: "0.00%" };
  }

  const diff = current - previous;
  const diffRupees = paisaToRupee(diff);
  const percentageChange = (diff / previous) * 100;
  const isPositive = diff >= 0;

  const value = `${isPositive ? "+" : ""}${diffRupees.toFixed(2)}`;
  const percentage = `${isPositive ? "+" : ""}${percentageChange.toFixed(2)}%`;

  return { value, isPositive, percentage };
}
