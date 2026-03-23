/**
 * NumberTicker — animated counting number.
 * Adapted from Magic UI pattern (copy-paste, uses existing `motion` dep).
 */
import { useEffect, useRef } from "react";
import { useMotionValue, useSpring, useTransform, motion } from "motion/react";
import { cn } from "@/lib/utils";

interface NumberTickerProps {
  value: number;
  /** Decimal precision (default 0) */
  decimalPlaces?: number;
  /** Custom formatter — receives the animated number, returns display string */
  formatter?: (value: number) => string;
  className?: string;
  /** Spring stiffness (default 100) */
  stiffness?: number;
  /** Spring damping (default 30) */
  damping?: number;
}

export function NumberTicker({
  value,
  decimalPlaces = 0,
  formatter,
  className,
  stiffness = 100,
  damping = 30,
}: NumberTickerProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const motionValue = useMotionValue(0);
  const spring = useSpring(motionValue, { stiffness, damping });
  const display = useTransform(spring, (current) =>
    formatter
      ? formatter(current)
      : current.toFixed(decimalPlaces),
  );

  useEffect(() => {
    motionValue.set(value);
  }, [value, motionValue]);

  return (
    <motion.span
      ref={ref}
      className={cn("font-mono tabular-nums", className)}
    >
      {display}
    </motion.span>
  );
}
