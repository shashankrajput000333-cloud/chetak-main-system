import { useState, useCallback, useRef, type ReactNode } from "react";
import { cn } from "@/lib/utils";

interface VirtualizedTableProps<T> {
  data: T[];
  rowHeight?: number;
  overscan?: number;
  maxHeight?: number;
  renderRow: (item: T, index: number) => ReactNode;
  header?: ReactNode;
  className?: string;
}

/**
 * E15: Virtualized table that only renders visible rows.
 * Uses manual virtualization — calculates visible range from scroll position,
 * renders spacer divs above/below for correct scroll height.
 */
export function VirtualizedTable<T>({
  data,
  rowHeight = 40,
  overscan = 5,
  maxHeight = 600,
  renderRow,
  header,
  className,
}: VirtualizedTableProps<T>) {
  const [scrollTop, setScrollTop] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);

  const totalHeight = data.length * rowHeight;

  // Calculate visible range
  const startIndex = Math.max(0, Math.floor(scrollTop / rowHeight) - overscan);
  const visibleCount = Math.ceil(maxHeight / rowHeight) + 2 * overscan;
  const endIndex = Math.min(data.length, startIndex + visibleCount);

  const topSpacer = startIndex * rowHeight;
  const bottomSpacer = Math.max(0, (data.length - endIndex) * rowHeight);

  const visibleItems = data.slice(startIndex, endIndex);

  const handleScroll = useCallback(() => {
    if (containerRef.current) {
      setScrollTop(containerRef.current.scrollTop);
    }
  }, []);

  return (
    <div
      data-testid="virtualized-table"
      className={cn("rounded-lg border border-border bg-card", className)}
    >
      {header && (
        <div className="sticky top-0 z-10 border-b border-border bg-card px-4 py-2 text-xs font-medium text-muted-foreground">
          {header}
        </div>
      )}
      <div
        ref={containerRef}
        onScroll={handleScroll}
        style={{ maxHeight, overflowY: "auto" }}
      >
        <div style={{ height: totalHeight, position: "relative" }}>
          <div style={{ height: topSpacer }} />
          {visibleItems.map((item, i) => (
            <div
              key={startIndex + i}
              style={{ height: rowHeight }}
              className="flex items-center"
            >
              {renderRow(item, startIndex + i)}
            </div>
          ))}
          <div style={{ height: bottomSpacer }} />
        </div>
      </div>
    </div>
  );
}
