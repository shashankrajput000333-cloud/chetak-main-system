import type { ReactNode } from "react";
import { useAuthStore } from "@/stores/auth.store";
import { AUTH_DISABLED } from "@/config";

export function RequireAuth({ children }: { children: ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (AUTH_DISABLED || isAuthenticated) return <>{children}</>;
  return null; // Login page will be shown by App
}
