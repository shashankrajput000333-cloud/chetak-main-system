import { clsx } from "clsx";
import type { ReactNode } from "react";

export interface SidebarItem {
  icon: ReactNode;
  label: string;
  path: string;
}

export interface SidebarProps {
  items: SidebarItem[];
  currentPath: string;
  onNavigate: (path: string) => void;
}

const Sidebar = ({ items, currentPath, onNavigate }: SidebarProps) => {
  return (
    <aside className="fixed left-0 top-0 z-40 h-screen w-60 border-r border-slate-700/50 bg-surface-800">
      {/* Logo */}
      <div className="flex h-16 items-center border-b border-slate-700/50 px-5">
        <span className="text-lg font-bold text-slate-200">Chetak</span>
      </div>

      {/* Navigation */}
      <nav className="flex flex-col gap-1 p-3" aria-label="Main navigation">
        {items.map((item) => {
          const isActive = currentPath === item.path;
          return (
            <button
              key={item.path}
              type="button"
              onClick={() => onNavigate(item.path)}
              className={clsx(
                "flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-sm font-medium transition-colors",
                isActive
                  ? "bg-indigo-500/20 text-indigo-400"
                  : "text-slate-400 hover:bg-surface-700 hover:text-slate-200"
              )}
              aria-current={isActive ? "page" : undefined}
            >
              <span className="flex h-5 w-5 shrink-0 items-center justify-center [&>svg]:h-5 [&>svg]:w-5">
                {item.icon}
              </span>
              {item.label}
            </button>
          );
        })}
      </nav>
    </aside>
  );
};

export default Sidebar;
