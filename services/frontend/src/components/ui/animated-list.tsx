/**
 * AnimatedList — items animate in one-by-one.
 * Adapted from Magic UI pattern (copy-paste, uses existing `motion` dep).
 */
import { AnimatePresence, motion } from "motion/react";
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface AnimatedListProps {
  children: ReactNode[];
  className?: string;
  /** Max visible items (older items fade out) */
  max?: number;
}

export function AnimatedList({
  children,
  className,
  max,
}: AnimatedListProps) {
  const items = max ? children.slice(-max) : children;

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <AnimatePresence initial={false}>
        {items.map((child, index) => (
          <motion.div
            key={index}
            layout
            initial={{ opacity: 0, y: 16, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, scale: 0.95 }}
            transition={{ duration: 0.2, ease: "easeOut" }}
          >
            {child}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
