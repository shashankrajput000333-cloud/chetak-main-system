import { useEffect, useRef, useState } from "react";

export function usePriceFlash(price: number): "up" | "down" | null {
  const prevPrice = useRef(price);
  const [flash, setFlash] = useState<"up" | "down" | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => {
    if (price !== prevPrice.current) {
      setFlash(price > prevPrice.current ? "up" : "down");
      prevPrice.current = price;
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => setFlash(null), 600);
    }
    return () => { if (timerRef.current) clearTimeout(timerRef.current); };
  }, [price]);

  return flash;
}
