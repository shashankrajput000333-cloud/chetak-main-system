import { Skeleton } from "@/components/ui/skeleton";

interface LoadingSkeletonProps {
  rows?: number;
}

export function LoadingSkeleton({ rows = 5 }: LoadingSkeletonProps) {
  return (
    <div className="p-6 space-y-4" data-testid="loading-skeleton">
      <Skeleton className="h-8 w-48 bg-[var(--color-surface-2)]" />
      <div className="space-y-3">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton
            key={i}
            className="h-12 w-full bg-[var(--color-surface-2)]"
          />
        ))}
      </div>
    </div>
  );
}
