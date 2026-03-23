/**
 * WidgetSkeleton — Suspense fallback for lazy-loaded dashboard widgets.
 * Renders a Card with animated skeleton lines matching typical widget content.
 */
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function WidgetSkeleton() {
  return (
    <Card className="h-full">
      <CardHeader className="pb-2 pt-4 px-4">
        <Skeleton className="h-4 w-24" />
      </CardHeader>
      <CardContent className="px-4 pb-4 space-y-2">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-3/4" />
      </CardContent>
    </Card>
  );
}
