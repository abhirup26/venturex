import { useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { Bell, ChevronDown, Menu, Search, X } from "lucide-react";

import { FilterBar } from "@/components/filters/FilterBar";
import { useClickOutside } from "@/hooks/useClickOutside";
import { useFilters } from "@/context/FilterContext";
import { titleForPath } from "@/lib/navigation";

import { NotificationsPopover } from "./NotificationsPopover";
import { ProfilePopover } from "./ProfilePopover";

interface TopbarProps {
  onOpenMenu: () => void;
}

export function Topbar({ onOpenMenu }: TopbarProps) {
  const { search, setSearch } = useFilters();
  const { pathname } = useLocation();
  const isRevenuePage = pathname.startsWith("/revenue");
  const isCustomerPage = pathname.startsWith("/customers");
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const notificationsRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useClickOutside(notificationsRef, () => setNotificationsOpen(false), notificationsOpen);
  useClickOutside(profileRef, () => setProfileOpen(false), profileOpen);

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-white">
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
          <p className="text-2xs font-medium uppercase tracking-[0.1em] text-slate-400">
            VentureX / Workspace
          </p>
          <h1 className="truncate text-[17px] font-semibold tracking-tight text-ink-900">
            {titleForPath(pathname)}
          </h1>
        </div>

        {!isRevenuePage && !isCustomerPage && (
        <div className="relative hidden min-w-0 sm:block sm:w-64">
          <Search
            size={15}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search metrics…"
            aria-label="Search dashboard metrics"
            className="input-field pl-9 pr-8"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-ink-700"
              aria-label="Clear search"
            >
              <X size={13} />
            </button>
          )}
        </div>
        )}

        <div className="flex items-center gap-1.5">
          <div className="relative max-sm:static" ref={notificationsRef}>
            <button
              type="button"
              onClick={() => {
                setNotificationsOpen((open) => !open);
                setProfileOpen(false);
              }}
              className="btn-quiet relative px-2"
              aria-label="Notifications"
              aria-expanded={notificationsOpen}
            >
              <Bell size={18} />
              <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-blue-600" />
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
              className="flex items-center gap-2 rounded-lg border border-line bg-white py-1 pl-1 pr-2 hover:bg-slate-50"
              aria-label="Open user menu"
              aria-expanded={profileOpen}
            >
              <span className="flex h-7 w-7 items-center justify-center rounded-md bg-[#0B1B33] text-2xs font-semibold text-white">
                VA
              </span>
              <span className="hidden text-left sm:block">
                <span className="block text-xs font-medium leading-tight text-ink-900">
                  Analyst
                </span>
                <span className="block text-2xs leading-tight text-slate-500">
                  Demo workspace
                </span>
              </span>
              <ChevronDown size={14} className="text-slate-400" />
            </button>
            {profileOpen && <ProfilePopover onClose={() => setProfileOpen(false)} />}
          </div>
        </div>
      </div>

            {!isRevenuePage && !isCustomerPage && (
        <>
          <div className="border-t border-line/70 px-4 py-2.5 sm:px-6 lg:px-8">
            <FilterBar />
          </div>

          <div className="flex items-center gap-2 border-t border-line/70 px-4 py-2 sm:hidden sm:px-6">
            <Search size={15} className="shrink-0 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search metrics…"
              aria-label="Search dashboard metrics"
              className="h-8 w-full border-0 bg-transparent text-sm text-ink-900 placeholder:text-slate-400 focus:outline-none"
            />
          </div>
        </>
      )}
    </header>
  );
}
