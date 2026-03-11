import { useState, useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import {
  LayoutDashboard,
  ArrowRightLeft,
  LineChart,
  Radio,
  ShieldAlert,
  BarChart3,
  Calculator,
  FlaskConical,
  Dice5,
  GitBranch,
  Plug,
  FileText,
  ScrollText,
  Brain,
  BrainCircuit,
  BookOpen,
  MessageSquareMore,
  PanelLeftClose,
  PanelLeft,
  Gauge,
  Grid3x3,
  Receipt,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface NavItem {
  icon: LucideIcon;
  label: string;
  path: string;
}

interface NavGroup {
  title: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    title: "Overview",
    items: [
      { icon: LayoutDashboard, label: "Dashboard", path: "/" },
      { icon: ArrowRightLeft, label: "Trading", path: "/trading" },
      { icon: MessageSquareMore, label: "AI Chat", path: "/chat" },
    ],
  },
  {
    title: "Strategies",
    items: [
      { icon: LineChart, label: "Strategies", path: "/strategies" },
      { icon: Radio, label: "Orchestrator", path: "/orchestrator" },
      { icon: Brain, label: "Intelligence", path: "/intelligence" },
    ],
  },
  {
    title: "Risk & Analytics",
    items: [
      { icon: ShieldAlert, label: "Risk", path: "/risk" },
      { icon: BarChart3, label: "Analytics", path: "/analytics" },
      { icon: Gauge, label: "Execution", path: "/execution" },
      { icon: Grid3x3, label: "Correlations", path: "/correlations" },
      { icon: Receipt, label: "Tax", path: "/tax" },
      { icon: BookOpen, label: "Trade Journal", path: "/journal" },
      { icon: Calculator, label: "Options", path: "/options" },
      { icon: BrainCircuit, label: "ML Dashboard", path: "/ml" },
    ],
  },
  {
    title: "Simulation",
    items: [
      { icon: FlaskConical, label: "Simulation", path: "/simulation" },
      { icon: Dice5, label: "Monte Carlo", path: "/monte-carlo" },
      { icon: GitBranch, label: "Walk-Forward", path: "/walk-forward" },
    ],
  },
  {
    title: "System",
    items: [
      { icon: Plug, label: "Brokers", path: "/brokers" },
      { icon: FileText, label: "Reports", path: "/reports" },
      { icon: ScrollText, label: "Audit", path: "/audit" },
    ],
  },
];

const STORAGE_KEY = "chetak-sidebar-collapsed";

export function Sidebar() {
  const location = useLocation();
  const navigate = useNavigate();
  const [collapsed, setCollapsed] = useState(() => {
    if (typeof window === "undefined") return false;
    const val = localStorage.getItem(STORAGE_KEY) === "true";
    // Set CSS var immediately so first paint has correct margin
    document.documentElement.style.setProperty(
      "--sidebar-width",
      val ? "60px" : "240px",
    );
    return val;
  });

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, String(collapsed));
    // Sync sidebar width to CSS variable so main content offsets correctly
    document.documentElement.style.setProperty(
      "--sidebar-width",
      collapsed ? "60px" : "240px",
    );
  }, [collapsed]);

  const isActive = (path: string) => {
    if (path === "/") return location.pathname === "/";
    return location.pathname.startsWith(path);
  };

  return (
    <aside
      className={cn(
        "fixed left-0 top-0 z-40 flex h-screen flex-col border-r border-border bg-sidebar transition-all duration-200",
        collapsed ? "w-[60px]" : "w-[240px]",
      )}
    >
      {/* Logo */}
      <div className="flex h-14 shrink-0 items-center border-b border-border px-4">
        <span className="text-lg font-bold text-foreground">
          {collapsed ? "C" : "Chetak"}
        </span>
      </div>

      {/* Navigation */}
      <ScrollArea className="flex-1 py-2">
        <nav className="flex flex-col gap-1 px-2" aria-label="Main navigation">
          {NAV_GROUPS.map((group, gi) => (
            <div key={group.title}>
              {gi > 0 && <Separator className="my-2" />}
              {!collapsed && (
                <span className="mb-1 block px-3 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
                  {group.title}
                </span>
              )}
              {group.items.map((item) => {
                const active = isActive(item.path);
                const btn = (
                  <Button
                    key={item.path}
                    variant={active ? "secondary" : "ghost"}
                    size={collapsed ? "icon" : "default"}
                    className={cn(
                      "w-full justify-start",
                      active &&
                        "bg-primary/15 text-primary hover:bg-primary/20 hover:text-primary",
                      collapsed && "justify-center",
                    )}
                    onClick={() => navigate(item.path)}
                    aria-current={active ? "page" : undefined}
                  >
                    <item.icon className="size-4 shrink-0" />
                    {!collapsed && (
                      <span className="truncate">{item.label}</span>
                    )}
                  </Button>
                );

                if (collapsed) {
                  return (
                    <Tooltip key={item.path} delayDuration={0}>
                      <TooltipTrigger asChild>{btn}</TooltipTrigger>
                      <TooltipContent side="right" sideOffset={8}>
                        {item.label}
                      </TooltipContent>
                    </Tooltip>
                  );
                }
                return btn;
              })}
            </div>
          ))}
        </nav>
      </ScrollArea>

      {/* Collapse toggle */}
      <div className="shrink-0 border-t border-border p-2">
        <Button
          variant="ghost"
          size={collapsed ? "icon" : "default"}
          className={cn("w-full", !collapsed && "justify-start")}
          onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {collapsed ? (
            <PanelLeft className="size-4" />
          ) : (
            <>
              <PanelLeftClose className="size-4 shrink-0" />
              <span>Collapse</span>
            </>
          )}
        </Button>
      </div>
    </aside>
  );
}
