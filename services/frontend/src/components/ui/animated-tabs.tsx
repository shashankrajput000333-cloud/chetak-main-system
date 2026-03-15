/**
 * AnimatedTabs — tabs with a moving background pill (layoutId animation).
 * Aceternity-inspired, uses motion/react for smooth tab indicator transitions.
 */
import { useState } from "react";
import { motion } from "motion/react";
import { cn } from "@/lib/utils";

interface Tab {
  id: string;
  label: string;
}

interface AnimatedTabsProps {
  tabs: Tab[];
  /** Called when active tab changes */
  onTabChange?: (id: string) => void;
  /** Default active tab id (defaults to first) */
  defaultTab?: string;
  className?: string;
}

export function AnimatedTabs({
  tabs,
  onTabChange,
  defaultTab,
  className,
}: AnimatedTabsProps) {
  const [activeTab, setActiveTab] = useState(defaultTab ?? tabs[0]?.id ?? "");

  function handleClick(id: string) {
    setActiveTab(id);
    onTabChange?.(id);
  }

  return (
    <div
      className={cn(
        "inline-flex items-center gap-1 rounded-lg bg-muted/50 p-1",
        className,
      )}
    >
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          onClick={() => handleClick(tab.id)}
          className={cn(
            "relative px-3 py-1.5 text-sm font-medium transition-colors duration-200",
            "rounded-md outline-none",
            activeTab === tab.id
              ? "text-foreground"
              : "text-muted-foreground hover:text-foreground/70",
          )}
        >
          {activeTab === tab.id && (
            <motion.div
              layoutId="animated-tab-pill"
              className="absolute inset-0 rounded-md bg-card shadow-sm"
              style={{ zIndex: 0 }}
              transition={{ type: "spring", stiffness: 350, damping: 30 }}
            />
          )}
          <span className="relative z-10">{tab.label}</span>
        </button>
      ))}
    </div>
  );
}
