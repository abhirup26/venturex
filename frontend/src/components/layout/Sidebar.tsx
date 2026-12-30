import { useEffect, useRef } from "react";
import { NavLink } from "react-router-dom";
import { ChartNoAxesCombined, PanelLeftClose, X } from "lucide-react";

import { NAV_ITEMS } from "@/lib/navigation";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

export function Sidebar({ open, onClose, collapsed, onToggleCollapse }: SidebarProps) {
  const asideRef = useRef<HTMLElement | null>(null);

  // iOS Safari ignores overflow:hidden on the page root, so block touch scrolling
  // on anything outside the drawer. Touches inside the drawer keep scrolling its
  // own link list. Desktop never blocks, because the drawer is not an overlay there.
  useEffect(() => {
    if (!open) return;

    const blockPageTouch = (event: TouchEvent) => {
      if (!window.matchMedia("(max-width: 1023px)").matches) return;
      const aside = asideRef.current;
      if (aside && !aside.contains(event.target as Node)) {
        event.preventDefault();
      }
    };

    document.addEventListener("touchmove", blockPageTouch, { passive: false });
    return () => document.removeEventListener("touchmove", blockPageTouch);
  }, [open]);

  // On desktop the sidebar is always visible; the collapse state only changes
  // the width. The mobile drawer follows the `open` prop.
  const width = collapsed ? "lg:w-[76px]" : "lg:w-[264px]";

  return (
    <>
      {open && (
        <button
          type="button"
          aria-label="Close navigation overlay"
          className="fixed inset-0 z-30 bg-slate-950/60 backdrop-blur-[2px] lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        ref={asideRef}
        aria-label="Primary navigation"
        className={[
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r bg-[var(--vx-sidebar)] transition-[width,transform] duration-200",
          "border-[color:var(--vx-sidebar-line)]",
          width,
          open ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        ].join(" ")}
      >
        <div className="flex items-center gap-2.5 px-4 pb-4 pt-5">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#6366f1] text-white shadow-sm shadow-indigo-950/40">
            <ChartNoAxesCombined size={19} strokeWidth={2.2} />
          </span>
          {!collapsed && (
            <span className="min-w-0">
              <span className="block text-[17px] font-semibold leading-tight tracking-tight text-white">
                VentureX
              </span>
              <span className="block text-2xs font-medium uppercase tracking-[0.12em] text-slate-400">
                QuickBite Intelligence
              </span>
            </span>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="ml-auto rounded-md p-1.5 text-slate-400 transition-colors hover:bg-white/10 hover:text-white lg:hidden"
          >
            <X size={18} />
          </button>
        </div>

        {!collapsed && (
          <div className="mx-4 mb-4 flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/[0.04] px-2.5 py-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
            <span className="text-2xs font-semibold uppercase tracking-[0.08em] text-amber-300">
              Demo data
            </span>
            <span className="ml-auto text-2xs text-slate-400">Synthetic</span>
          </div>
        )}

        <div className="flex-1 overflow-y-auto overscroll-contain px-3 pb-4">
          {!collapsed && (
            <p className="px-3 pb-2 pt-1 text-2xs font-semibold uppercase tracking-[0.14em] text-slate-500">
              Workspace
            </p>
          )}
          <nav aria-label="Menu">
            <ul className="space-y-0.5">
              {NAV_ITEMS.map((item) => (
                <li key={item.path}>
                  <NavLink
                    to={item.path}
                    end={item.path === "/"}
                    onClick={onClose}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      [
                        "sidebar-link",
                        collapsed ? "lg:justify-center lg:px-2" : "",
                        isActive ? "sidebar-link-active" : "",
                      ].join(" ")
                    }
                  >
                    <item.icon size={16} strokeWidth={1.9} className="shrink-0" />
                    {!collapsed && <span className="truncate">{item.label}</span>}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>

        <div className="border-t border-[color:var(--vx-sidebar-line)] px-3 py-3">
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
            aria-expanded={!collapsed}
            className="flex w-full items-center justify-center gap-2 rounded-lg px-2 py-1.5 text-xs font-medium text-slate-400 transition-colors hover:bg-white/[0.06] hover:text-white lg:justify-start lg:px-3"
          >
            <PanelLeftClose size={15} className={`shrink-0 transition-transform ${collapsed ? "rotate-180" : ""}`} />
            {!collapsed && <span className="truncate">Collapse</span>}
          </button>
          {!collapsed && (
            <div className="mt-2 px-2 text-2xs text-slate-500">
              <p>VentureX v3.0</p>
              <p className="mt-0.5">Revenue · Products · Marketing</p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
