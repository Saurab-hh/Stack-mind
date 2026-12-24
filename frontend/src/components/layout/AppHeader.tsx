import { BarChart3, FolderGit2, LayoutDashboard, LogOut, User as UserIcon } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { UserResponse } from "@/types/api";

interface AppHeaderProps {
  user: UserResponse | null;
  onLogout: () => void;
}

export function StackMindMark({ className = "h-5 w-5" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="2.5" y="2.5" width="7" height="7" rx="1.5" className="stroke-blue-400" strokeWidth="1.7" />
      <rect x="14.5" y="2.5" width="7" height="7" rx="1.5" className="stroke-slate-400" strokeWidth="1.7" />
      <rect x="8.5" y="14.5" width="7" height="7" rx="1.5" className="stroke-emerald-400" strokeWidth="1.7" />
      <path d="M9.5 6H14.5M6 9.5V12.5C6 13.6 6.9 14.5 8 14.5H8.5M18 9.5V12.5C18 13.6 17.1 14.5 16 14.5H15.5" className="stroke-slate-500" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function AppHeader({ user, onLogout }: AppHeaderProps) {
  const location = useLocation();
  const navItems = [
    { label: "Dashboard", to: "/dashboard", icon: LayoutDashboard, active: location.pathname === "/dashboard" },
    { label: "Repositories", to: "/repositories", icon: FolderGit2, active: location.pathname.startsWith("/repositories") },
    { label: "Analytics", to: "/analytics", icon: BarChart3, active: location.pathname === "/analytics" },
  ];

  return (
    <>
      <header className="sticky top-0 z-40 h-14 border-b border-border bg-[#080A0D]/90 backdrop-blur-md">
        <div className="mx-auto flex h-full max-w-[1320px] items-center justify-between gap-4 px-6 sm:px-10">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex shrink-0 items-center gap-2.5">
              <span className="flex h-8 w-8 items-center justify-center rounded-md border border-border bg-[#0F1218]">
                <StackMindMark className="h-4 w-4" />
              </span>
              <span className="font-display text-base font-semibold tracking-tight text-foreground">
                StackMind
              </span>
            </Link>

            <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                      item.active
                        ? "bg-secondary text-foreground"
                        : "text-muted-foreground hover:bg-secondary/50 hover:text-foreground",
                    )}
                  >
                    <Icon className={cn("h-4 w-4", item.active ? "text-primary" : "text-muted-foreground")} />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>

          <div className="flex shrink-0 items-center gap-3">
            {user ? (
              <>
                <div className="hidden items-center gap-2 rounded-md border border-border bg-[#0F1218] px-2.5 py-1 sm:flex">
                  <UserIcon className="h-3.5 w-3.5 text-blue-400" />
                  <span className="font-mono text-xs text-foreground">{user.username}</span>
                </div>
                <Button size="sm" variant="outline" onClick={onLogout} className="gap-1.5">
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </Button>
              </>
            ) : (
              <Link to="/auth">
                <Button size="sm">Sign In</Button>
              </Link>
            )}
          </div>
        </div>
      </header>

      {/* Dedicated Mobile Bottom Navigation */}
      <nav
        aria-label="Mobile Navigation"
        className="fixed inset-x-0 bottom-0 z-40 grid h-14 grid-cols-3 border-t border-border bg-[#090B0E]/95 backdrop-blur-md md:hidden"
      >
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              className={cn(
                "flex flex-col items-center justify-center gap-1 text-[11px] font-medium transition-colors",
                item.active ? "text-primary" : "text-muted-foreground",
              )}
            >
              <Icon className="h-4 w-4" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}
