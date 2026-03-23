import { useNavigate } from "react-router-dom";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import {
  LayoutDashboard,
  ArrowRightLeft,
  Activity,
  Globe,
  BarChart3,
  FileText,
  BookOpen,
  BrainCircuit,
  Cpu,
  Brain,
  TrendingUp,
  Target,
  Microscope,
  ShieldAlert,
  Server,
  Calculator,
  Plug,
  ScrollText,
  FlaskConical,
  ScanSearch,
  MessageSquareMore,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

interface PageLink {
  icon: LucideIcon;
  label: string;
  path: string;
  zone: string;
}

const PAGES: PageLink[] = [
  // Monitor
  { icon: LayoutDashboard, label: "Command Center", path: "/", zone: "Monitor" },
  { icon: Activity, label: "Strategy Monitor", path: "/strategies", zone: "Monitor" },
  { icon: Globe, label: "Market Pulse", path: "/market", zone: "Monitor" },
  { icon: ArrowRightLeft, label: "Positions & Orders", path: "/trading", zone: "Monitor" },
  // Performance
  { icon: BarChart3, label: "Analytics", path: "/analytics", zone: "Performance" },
  { icon: FileText, label: "Reports", path: "/reports", zone: "Performance" },
  { icon: BookOpen, label: "Trade Journal", path: "/journal", zone: "Performance" },
  // Intelligence
  { icon: BrainCircuit, label: "ML Pipeline", path: "/ml", zone: "Intelligence" },
  { icon: Cpu, label: "Autonomous Hub", path: "/autonomous", zone: "Intelligence" },
  { icon: Brain, label: "Intelligence Center", path: "/intelligence", zone: "Intelligence" },
  { icon: TrendingUp, label: "Sentiment", path: "/sentiment", zone: "Intelligence" },
  { icon: Target, label: "Walk-Forward", path: "/walk-forward", zone: "Intelligence" },
  { icon: Microscope, label: "Monte Carlo", path: "/monte-carlo", zone: "Intelligence" },
  // System
  { icon: ShieldAlert, label: "Risk & Compliance", path: "/risk", zone: "System" },
  { icon: Server, label: "System Health", path: "/system", zone: "System" },
  { icon: Calculator, label: "Options Lab", path: "/options", zone: "System" },
  { icon: Plug, label: "Brokers", path: "/brokers", zone: "System" },
  { icon: ScrollText, label: "Audit", path: "/audit", zone: "System" },
  // Simulate
  { icon: FlaskConical, label: "Backtest Results", path: "/backtest", zone: "Simulate" },
  { icon: ScanSearch, label: "Scanner Results", path: "/scanner", zone: "Simulate" },
  // Always visible
  { icon: MessageSquareMore, label: "AI Chat", path: "/chat", zone: "Chat" },
];

export function CommandPalette({
  open,
  onOpenChange,
}: CommandPaletteProps) {
  const navigate = useNavigate();

  const goTo = (path: string) => {
    navigate(path);
    onOpenChange(false);
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput placeholder="Navigate to page..." />
      <CommandList>
        <CommandEmpty>No results found.</CommandEmpty>

        <CommandGroup heading="Pages">
          {PAGES.map((p) => (
            <CommandItem key={p.path} onSelect={() => goTo(p.path)}>
              <p.icon className="mr-2 size-4" />
              {p.label}
              <span className="ml-auto text-[10px] text-muted-foreground">{p.zone}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandSeparator />

        <CommandGroup heading="Actions">
          <CommandItem onSelect={() => goTo("/chat")}>
            <MessageSquareMore className="mr-2 size-4" />
            Open AI Chat
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}
