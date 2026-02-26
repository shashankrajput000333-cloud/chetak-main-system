import { useState, type ReactNode } from "react";
import {
  GripVertical,
  Maximize2,
  Minimize2,
  MoreVertical,
  X,
} from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface WidgetShellProps {
  title: string;
  icon?: ReactNode;
  children: ReactNode;
  onRemove?: () => void;
  className?: string;
}

export function WidgetShell({
  title,
  icon,
  children,
  onRemove,
  className,
}: WidgetShellProps) {
  const [maximized, setMaximized] = useState(false);

  const content = (
    <div
      className={cn(
        "relative flex h-full flex-col rounded-lg border border-border/40 bg-card",
        className,
      )}
    >
      {/* Title bar */}
      <div className="flex items-center justify-between border-b border-border/30 px-3 py-1.5">
        <div className="flex items-center gap-2 min-w-0">
          <div className="drag-handle cursor-grab text-muted-foreground/50 hover:text-muted-foreground transition-colors">
            <GripVertical className="h-3.5 w-3.5" />
          </div>
          {icon && (
            <span className="text-muted-foreground">{icon}</span>
          )}
          <span className="truncate text-xs font-medium text-muted-foreground">
            {title}
          </span>
        </div>

        <div className="flex items-center gap-0.5">
          <Button
            variant="ghost"
            size="icon"
            className="h-5 w-5 text-muted-foreground/50 hover:text-muted-foreground"
            onClick={() => setMaximized(true)}
          >
            <Maximize2 className="h-3 w-3" />
          </Button>

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="h-5 w-5 text-muted-foreground/50 hover:text-muted-foreground"
              >
                <MoreVertical className="h-3 w-3" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-36">
              <DropdownMenuItem onClick={() => setMaximized(true)}>
                <Maximize2 className="mr-2 h-3.5 w-3.5" />
                Maximize
              </DropdownMenuItem>
              {onRemove && (
                <DropdownMenuItem
                  onClick={onRemove}
                  className="text-loss focus:text-loss"
                >
                  <X className="mr-2 h-3.5 w-3.5" />
                  Remove
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      {/* Widget content */}
      <div className="flex-1 overflow-auto p-[var(--density-widget-padding)]">
        {children}
      </div>
    </div>
  );

  return (
    <>
      {content}

      {/* Maximized overlay */}
      <Dialog open={maximized} onOpenChange={setMaximized}>
        <DialogContent className="flex h-[90vh] max-w-[90vw] flex-col p-0">
          <div className="flex items-center justify-between border-b border-border/30 px-4 py-2">
            <div className="flex items-center gap-2">
              {icon && (
                <span className="text-muted-foreground">{icon}</span>
              )}
              <span className="text-sm font-medium">{title}</span>
            </div>
            <Button
              variant="ghost"
              size="icon"
              className="h-6 w-6"
              onClick={() => setMaximized(false)}
            >
              <Minimize2 className="h-4 w-4" />
            </Button>
          </div>
          <div className="flex-1 overflow-auto p-4">{children}</div>
        </DialogContent>
      </Dialog>
    </>
  );
}
