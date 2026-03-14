import { useNavigate } from "react-router-dom";
import { useAuthStore } from "@/stores/authStore";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Badge } from "@/components/ui/badge";
import { Search, LogOut, User, Settings, ShieldAlert } from "lucide-react";
import { MarketStatus } from "@/components/trading/market-status";
import { MarketTicker } from "@/components/trading/market-ticker";
import { ConnectionBadge } from "@/components/trading/connection-badge";
import { cn } from "@/lib/utils";

interface HeaderProps {
  onSearchClick: () => void;
  killSwitchActive: boolean;
}

export function Header({
  onSearchClick,
  killSwitchActive,
}: HeaderProps) {
  const navigate = useNavigate();
  const username = useAuthStore((s) => s.username);
  const logout = useAuthStore((s) => s.logout);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-background px-4">
      {/* Left: search trigger */}
      <Button
        variant="outline"
        size="sm"
        className="gap-2 text-muted-foreground"
        onClick={onSearchClick}
      >
        <Search className="size-4" />
        <span className="hidden md:inline">Search...</span>
        <Badge
          variant="secondary"
          className="ml-1 hidden text-[10px] md:inline-flex"
        >
          Ctrl+K
        </Badge>
      </Button>

      {/* Center: market indices ticker */}
      <div className="hidden lg:flex">
        <MarketTicker />
      </div>

      {/* Right: status indicators + kill switch status (read-only) + user */}
      <div className="flex items-center gap-3">
        <MarketStatus />
        <ConnectionBadge />

        {/* Kill switch status indicator (display only — toggle via AI Chat T3) */}
        <Badge
          variant={killSwitchActive ? "destructive" : "secondary"}
          className={cn(
            "gap-1 text-xs",
            killSwitchActive && "animate-pulse",
          )}
        >
          <ShieldAlert className="size-3" />
          {killSwitchActive ? "HALTED" : "GO"}
        </Badge>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="sm" className="gap-2">
              <div className="flex size-6 items-center justify-center rounded-full bg-primary/20 text-xs font-bold text-primary">
                {(username ?? "U")[0].toUpperCase()}
              </div>
              <span className="hidden text-sm text-muted-foreground md:inline">
                {username ?? "User"}
              </span>
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            <DropdownMenuItem disabled>
              <User className="mr-2 size-4" />
              Profile
            </DropdownMenuItem>
            <DropdownMenuItem disabled>
              <Settings className="mr-2 size-4" />
              Settings
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={handleLogout}>
              <LogOut className="mr-2 size-4" />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
