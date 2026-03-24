import { useAuthStore } from "@/stores/auth.store";
import { AUTH_DISABLED } from "@/config";
import { AppShell } from "@/components/shell/app-shell";
import { CommandPalette } from "@/components/shell/command-palette";
import { LoginPage } from "@/features/auth/login-page";

export function App() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);

  if (!isAuthenticated && !AUTH_DISABLED) {
    return <LoginPage />;
  }

  return (
    <>
      <AppShell />
      <CommandPalette />
    </>
  );
}
