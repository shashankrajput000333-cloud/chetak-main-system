import type { ReactNode } from "react";
import { ShieldX } from "lucide-react";
import { useAuthStore, type UserRole } from "@/stores/authStore";

export interface RequireRoleProps {
  roles: UserRole[];
  children: ReactNode;
}

const RequireRole = ({ roles, children }: RequireRoleProps) => {
  const role = useAuthStore((s) => s.role);

  if (!roles.includes(role)) {
    return (
      <div className="flex min-h-[400px] items-center justify-center p-6">
        <div className="w-full max-w-md rounded-xl border border-red-500/30 bg-surface-800 p-8 text-center shadow-xl">
          <div className="mb-4 flex justify-center">
            <div className="rounded-full bg-red-500/10 p-4">
              <ShieldX className="h-12 w-12 text-red-500" />
            </div>
          </div>
          <h2 className="mb-2 text-xl font-semibold text-slate-200">
            Access Denied
          </h2>
          <p className="mb-4 text-sm text-slate-400">
            You don't have permission to access this resource.
          </p>
          <p className="text-xs text-slate-500">
            Required role: {roles.join(" or ")} | Your role: {role}
          </p>
        </div>
      </div>
    );
  }

  return <>{children}</>;
};

export default RequireRole;
