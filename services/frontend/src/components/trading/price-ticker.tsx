import { useRef, useState, useEffect } from "react";
import { cn } from "@/lib/utils";
import { formatINRDecimal, formatPercent } from "@/lib/formatters";

interface PriceTickerProps {
  price: number;
  prevClose?: number;
  symbol?: string;
  className?: string;
}

export function PriceTicker({
  price,
  prevClose,
  symbol,
  className,
}: PriceTickerProps) {
  const prevRef = useRef(price);
  const [flash, setFlash] = useState<"up" | "down" | null>(null);

  useEffect(() => {
    if (price > prevRef.current) {
      setFlash("up");
    } else if (price < prevRef.current) {
      setFlash("down");
    }
    prevRef.current = price;

    const timer = setTimeout(() => setFlash(null), 300);
    return () => clearTimeout(timer);
  }, [price]);

  const change = prevClose ? price - prevClose : 0;
  const changePct = prevClose ? (change / prevClose) * 100 : 0;

  return (
    <div
      className={cn(
        "inline-flex items-baseline gap-2 rounded px-1.5 py-0.5 transition-colors duration-300",
        flash === "up" && "bg-profit/10",
        flash === "down" && "bg-loss/10",
        className,
      )}
    >
      {symbol && (
        <span className="text-sm font-medium text-foreground">{symbol}</span>
      )}
      <span className="font-mono-price text-sm font-semibold text-foreground">
        {formatINRDecimal(price)}
      </span>
      {prevClose !== undefined && change !== 0 && (
        <span
          className={cn(
            "font-mono-price text-xs",
            change > 0 ? "text-profit" : "text-loss",
          )}
        >
          {change > 0 ? "+" : ""}
          {change.toFixed(2)} ({formatPercent(changePct)})
        </span>
      )}
    </div>
  );
}
