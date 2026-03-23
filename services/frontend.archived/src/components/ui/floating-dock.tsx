/**
 * FloatingDock — macOS dock-style icon bar with scale-on-hover.
 * Aceternity-inspired, uses motion for spring hover scaling.
 */
import { motion } from "motion/react";
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface DockItem {
  id: string;
  icon: ReactNode;
  label: string;
  onClick?: () => void;
}

interface FloatingDockProps {
  items: DockItem[];
  className?: string;
}

export function FloatingDock({ items, className }: FloatingDockProps) {
  return (
    <div
      className={cn(
        "inline-flex items-end gap-2 rounded-2xl bg-card/80 border border-border/50 px-3 py-2",
        "backdrop-blur-sm",
        className,
      )}
    >
      {items.map((item) => (
        <motion.button
          key={item.id}
          type="button"
          onClick={item.onClick}
          className="flex flex-col items-center gap-0.5 outline-none group"
          whileHover={{ scale: 1.3, y: -4 }}
          transition={{ type: "spring", stiffness: 300, damping: 20 }}
          title={item.label}
        >
          <div className="h-8 w-8 flex items-center justify-center rounded-lg bg-muted/50 group-hover:bg-primary/10 transition-colors">
            {item.icon}
          </div>
          <span className="text-[9px] text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity">
            {item.label}
          </span>
        </motion.button>
      ))}
    </div>
  );
}
