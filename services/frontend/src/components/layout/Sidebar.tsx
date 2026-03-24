import { useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  Brain,
  Workflow,
  Shield,
  BarChart3,
  Cpu,
  FlaskConical,
  Building2,
  Landmark,
  Wrench,
  MessageSquare,
  Settings,
  Activity,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { NAV_ITEMS } from "@/lib/constants";
import { Tooltip, TooltipContent, TooltipTrigger, TooltipProvider } from "@/components/ui/tooltip";
import { KillSwitch } from "@/components/controls/KillSwitch";
import { HaltAll } from "@/components/controls/HaltAll";

/** Maps icon string names from NAV_ITEMS to actual Lucide components */
const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  LayoutDashboard,
  Brain,
  Workflow,
  Shield,
  BarChart3,
  Cpu,
  FlaskConical,
  Building2,
  Landmark,
  Wrench,
  MessageSquare,
  Settings,
  Activity,
};

export function Sidebar() {
  const location = useLocation();
  const navigate = useNavigate();

  return (
    <TooltipProvider delayDuration={200}>
      <aside
        data-testid="sidebar"
        className="flex flex-col h-full w-[var(--sidebar-w)] bg-[var(--color-surface-1)] border-r border-[var(--color-border)]"
      >
        {/* Logo area */}
        <div className="flex items-center justify-center h-[var(--topbar-h)] border-b border-[var(--color-border)]">
          <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[var(--color-primary-muted)]">
            <span className="text-xs font-bold text-[var(--color-primary)] tracking-tight">C4</span>
          </div>
        </div>

        {/* Navigation icons */}
        <nav className="flex-1 flex flex-col items-center py-2 gap-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = ICON_MAP[item.icon];
            const isActive =
              item.path === "/"
                ? location.pathname === "/"
                : location.pathname.startsWith(item.path);

            return (
              <Tooltip key={item.id}>
                <TooltipTrigger asChild>
                  <button
                    onClick={() => navigate(item.path)}
                    data-testid={`nav-${item.id}`}
                    className={cn(
                      "flex items-center justify-center w-10 h-10 rounded-md transition-colors",
                      isActive
                        ? "bg-[var(--color-primary-muted)] text-[var(--color-primary)]"
                        : "text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)] hover:bg-[rgba(255,255,255,0.03)]"
                    )}
                  >
                    {Icon && <Icon className="w-[var(--density-icon-size)] h-[var(--density-icon-size)]" />}
                  </button>
                </TooltipTrigger>
                <TooltipContent side="right" sideOffset={8}>
                  {item.label}
                </TooltipContent>
              </Tooltip>
            );
          })}
        </nav>

        {/* Emergency controls — always visible at bottom */}
        <div className="flex flex-col items-center gap-2 py-3 border-t border-[var(--color-border)]">
          <HaltAll />
          <KillSwitch />
        </div>
      </aside>
    </TooltipProvider>
  );
}
