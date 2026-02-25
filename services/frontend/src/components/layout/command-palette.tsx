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
  Plus,
  Power,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface CommandPaletteProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onKillSwitchToggle?: () => void;
}

interface PageLink {
  icon: LucideIcon;
  label: string;
  path: string;
}

const PAGES: PageLink[] = [
  { icon: LayoutDashboard, label: "Dashboard", path: "/" },
  { icon: ArrowRightLeft, label: "Trading", path: "/trading" },
  { icon: LineChart, label: "Strategies", path: "/strategies" },
  { icon: Radio, label: "Orchestrator", path: "/orchestrator" },
  { icon: ShieldAlert, label: "Risk", path: "/risk" },
  { icon: BarChart3, label: "Analytics", path: "/analytics" },
  { icon: Calculator, label: "Options", path: "/options" },
  { icon: FlaskConical, label: "Simulation", path: "/simulation" },
  { icon: Dice5, label: "Monte Carlo", path: "/monte-carlo" },
  { icon: GitBranch, label: "Walk-Forward", path: "/walk-forward" },
  { icon: Plug, label: "Brokers", path: "/brokers" },
  { icon: FileText, label: "Reports", path: "/reports" },
  { icon: ScrollText, label: "Audit", path: "/audit" },
];

export function CommandPalette({
  open,
  onOpenChange,
  onKillSwitchToggle,
}: CommandPaletteProps) {
  const navigate = useNavigate();

  const goTo = (path: string) => {
    navigate(path);
    onOpenChange(false);
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput placeholder="Type a command or search..." />
      <CommandList>
        <CommandEmpty>No results found.</CommandEmpty>

        <CommandGroup heading="Navigation">
          {PAGES.map((p) => (
            <CommandItem key={p.path} onSelect={() => goTo(p.path)}>
              <p.icon className="mr-2 size-4" />
              {p.label}
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandSeparator />

        <CommandGroup heading="Actions">
          <CommandItem onSelect={() => goTo("/strategies")}>
            <Plus className="mr-2 size-4" />
            Create Strategy
          </CommandItem>
          {onKillSwitchToggle && (
            <CommandItem
              onSelect={() => {
                onKillSwitchToggle();
                onOpenChange(false);
              }}
            >
              <Power className="mr-2 size-4" />
              Toggle Kill Switch
            </CommandItem>
          )}
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}
