import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Bell, ChevronDown, LogOut, Menu } from "lucide-react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { FilterBar } from "@/components/filters/FilterBar";
import { useClickOutside } from "@/hooks/useClickOutside";
import { titleForPath } from "@/lib/navigation";
import { useAuth } from "@/context/auth-context";

import { GlobalSearch } from "./GlobalSearch";
import { NotificationsPopover } from "./NotificationsPopover";
import { ProfilePopover } from "./ProfilePopover";
import { ThemeSwitcher } from "./ThemeSwitcher";

interface TopbarProps {
  onOpenMenu: () => void;
  collapsed?: boolean;
}

export function Topbar({ onOpenMenu, collapsed = false }: TopbarProps) {
  const { pathname } = useLocation();
  // Only show the global filter bar on pages whose data actually uses these
  // filters. Admin and utility pages do not read them, so showing the controls
  // there would look broken.
  const FILTER_ROUTES = [
    "/",
    "/products",
    "/marketing",
    "/financial",
    "/business-intelligence",
    "/decision-intelligence",
    "/predictive-intelligence",
    "/enterprise-intelligence",
  ];
  const showFilters = FILTER_ROUTES.includes(pathname);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [signOutOpen, setSignOutOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const displayName = user?.username ?? "Analyst";
  const initials = displayName.slice(0, 2).toUpperCase();
  const roleLabel = user?.role ? user.role.replace(/_/g, " ") : "Demo workspace";
  const notificationsRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useClickOutside(notificationsRef, () => setNotificationsOpen(false), notificationsOpen);
  useClickOutside(profileRef, () => setProfileOpen(false), profileOpen);

  // Escape closes an open dropdown and returns focus to normal page flow.
  useEffect(() => {
    if (!notificationsOpen && !profileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setNotificationsOpen(false);
        setProfileOpen(false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [notificationsOpen, profileOpen]);

  async function handleSignOut() {
    setSigningOut(true);
    try {
      await signOut();
      navigate("/login", { replace: true });
    } finally {
      setSigningOut(false);
      setSignOutOpen(false);
    }
  }

  return (
    <>
    <header className="sticky top-0 z-20 border-b border-line bg-[color:var(--vx-surface)]/95 backdrop-blur">
      <div className="relative flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3 sm:px-6 lg:px-8">
        <button
          type="button"
          onClick={onOpenMenu}
          className="btn-quiet -ml-1 px-2 lg:hidden"
          aria-label="Open navigation"
        >
          <Menu size={19} />
        </button>

        <div className="min-w-0 flex-1">
          <p className="text-2xs font-medium uppercase tracking-[0.12em] text-slate-400 dark:text-slate-500">
            VentureX{collapsed ? "" : " / Workspace"}
          </p>
          <h1 className="truncate text-[17px] font-semibold tracking-tight text-ink-900">
            {titleForPath(pathname)}
          </h1>
        </div>

        <GlobalSearch />

        <ThemeSwitcher />

        <div className="flex items-center gap-1.5">
          <div className="relative max-sm:static" ref={notificationsRef}>
            <button
              type="button"
              onClick={() => {
                setNotificationsOpen((open) => !open);
                setProfileOpen(false);
              }}
              className="btn-quiet group relative px-2"
              aria-label="Notifications"
              aria-expanded={notificationsOpen}
            >
              <Bell size={18} className="transition-transform duration-200 group-hover:-rotate-6" />
              <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#6366f1] ring-2 ring-[color:var(--vx-surface)] transition-transform duration-200 group-hover:scale-125 group-active:scale-95" />
            </button>
            {notificationsOpen && <NotificationsPopover />}
          </div>

          <div className="relative max-sm:static" ref={profileRef}>
            <button
              type="button"
              onClick={() => {
                setProfileOpen((open) => !open);
                setNotificationsOpen(false);
              }}
              className="flex items-center gap-2 rounded-[10px] border border-line bg-surface py-1 pl-1 pr-2 transition-[color,background-color,border-color,transform] duration-200 hover:border-blue-300/70 hover:bg-slate-50 active:scale-[0.98] dark:hover:border-blue-500/40 dark:hover:bg-white/[0.04]"
              aria-label="Open user menu"
              aria-expanded={profileOpen}
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-600 text-2xs font-semibold text-white">
                {initials}
              </span>
              <span className="hidden text-left sm:block">
                <span className="block max-w-[120px] truncate text-xs font-medium leading-tight text-ink-900">
                  {displayName}
                </span>
                <span className="block max-w-[120px] truncate text-2xs capitalize leading-tight text-slate-500 dark:text-slate-400">
                  {roleLabel}
                </span>
              </span>
              <ChevronDown size={14} className="text-slate-400" />
            </button>
            {profileOpen && <ProfilePopover onClose={() => setProfileOpen(false)} />}
          </div>

          <button
            type="button"
            onClick={() => {
              setProfileOpen(false);
              setNotificationsOpen(false);
              setSignOutOpen(true);
            }}
            className="btn-quiet px-2 text-slate-600 hover:text-red-600 dark:text-slate-300 dark:hover:text-red-400"
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut size={17} />
            <span className="hidden text-xs font-medium xl:inline">Sign out</span>
          </button>
        </div>
      </div>

      {showFilters && (
        <div className="border-t border-line/70 bg-[color:var(--vx-surface)]/60 px-4 py-2.5 sm:px-6 lg:px-8">
          <FilterBar />
        </div>
      )}
    </header>
    {/* Outside the header: the header backdrop-blur would otherwise confine this fixed overlay. */}
    <ConfirmDialog
      open={signOutOpen}
      title="Sign out?"
      message="You will need to sign in again to use VentureX."
      confirmLabel="Sign out"
      cancelLabel="Cancel"
      tone="danger"
      loading={signingOut}
      onConfirm={handleSignOut}
      onCancel={() => setSignOutOpen(false)}
    />
    </>
  );
}
