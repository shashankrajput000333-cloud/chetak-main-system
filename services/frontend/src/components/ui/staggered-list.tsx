/**
 * StaggeredList — motion.div children with configurable stagger delay.
 * Each child fades in + slides up with increasing delay.
 */
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface StaggeredListProps {
  children: ReactNode[];
  className?: string;
  /** Delay per item in ms (default 40) */
  staggerMs?: number;
  /** Base animation duration in ms (default 200) */
  durationMs?: number;
}

export function StaggeredList({
  children,
  className,
  staggerMs = 40,
  durationMs = 200,
}: StaggeredListProps) {
  return (
    <div className={cn("space-y-1", className)}>
      {children.map((child, i) => (
        <motion.div
          key={i}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{
            duration: durationMs / 1000,
            delay: (i * staggerMs) / 1000,
            ease: "easeOut",
          }}
        >
          {child}
        </motion.div>
      ))}
    </div>
  );
}
