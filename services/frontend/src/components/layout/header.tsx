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
import { Search, LogOut, User, Settings } from "lucide-react";
import { MarketStatus } from "@/components/trading/market-status";
import { MarketTicker } from "@/components/trading/market-ticker";
import { ConnectionBadge } from "@/components/trading/connection-badge";
import { KillSwitchButton } from "@/components/trading/kill-switch-button";

interface HeaderProps {
  onSearchClick: () => void;
  killSwitchActive: boolean;
  killSwitchLoading: boolean;
  onKillSwitchToggle: () => void;
}

export function Header({
  onSearchClick,
  killSwitchActive,
  killSwitchLoading,
  onKillSwitchToggle,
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

      {/* Right: status indicators + kill switch + user */}
      <div className="flex items-center gap-3">
        <MarketStatus />
        <ConnectionBadge />

        <KillSwitchButton
          isActive={killSwitchActive}
          onToggle={onKillSwitchToggle}
          loading={killSwitchLoading}
        />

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
