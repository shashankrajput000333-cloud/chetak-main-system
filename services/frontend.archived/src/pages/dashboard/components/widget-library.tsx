/**
 * Widget Library Panel — side sheet listing all available widgets.
 * "Add" button adds a widget to the dashboard grid.
 */
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Plus } from "lucide-react";
import {
  getWidgetsByCategory,
  CATEGORY_LABELS,
  type WidgetDefinition,
  type WidgetCategory,
} from "../widget-registry";

interface WidgetLibraryProps {
  activeWidgets: string[];
  onAddWidget: (widgetId: string) => void;
}

export function WidgetLibrary({ activeWidgets, onAddWidget }: WidgetLibraryProps) {
  const grouped = getWidgetsByCategory();
  const categories = Array.from(grouped.entries()) as [WidgetCategory, WidgetDefinition[]][];

  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button variant="outline" size="sm">
          <Plus className="mr-1 h-3.5 w-3.5" />
          Add Widget
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="w-72 overflow-y-auto">
        <SheetHeader>
          <SheetTitle>Widget Library</SheetTitle>
        </SheetHeader>
        <div className="mt-4 space-y-5">
          {categories.map(([category, widgets]) => (
            <div key={category}>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                {CATEGORY_LABELS[category]}
              </h3>
              <div className="space-y-1">
                {widgets.map((widget) => {
                  const isActive = activeWidgets.includes(widget.id);
                  const Icon = widget.icon;
                  return (
                    <div
                      key={widget.id}
                      className="flex items-center justify-between rounded-md border border-border/40 px-3 py-2"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <Icon className="h-4 w-4 text-muted-foreground shrink-0" />
                        <span className="truncate text-sm">{widget.title}</span>
                      </div>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-6 w-6 shrink-0"
                        disabled={isActive}
                        onClick={() => onAddWidget(widget.id)}
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </SheetContent>
    </Sheet>
  );
}
