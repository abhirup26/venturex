import { useEffect, useRef } from "react";
import { NavLink } from "react-router-dom";
import { ChartNoAxesCombined, X } from "lucide-react";

import { NAV_ITEMS } from "@/lib/navigation";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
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

  return (
    <>
      {open && (
        <button
          type="button"
          aria-label="Close navigation overlay"
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={onClose}
        />
      )}

      <aside
        ref={asideRef}
        className={[
          "fixed inset-y-0 left-0 z-40 flex w-[264px] flex-col bg-[#0B1B33] transition-transform duration-200",
          "lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        ].join(" ")}
        aria-label="Primary navigation"
      >
        <div className="flex items-center gap-2.5 px-5 pb-5 pt-5">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white">
            <ChartNoAxesCombined size={19} strokeWidth={2.2} />
          </span>
          <div className="min-w-0">
            <p className="text-[17px] font-semibold leading-tight tracking-tight text-white">
              VentureX
            </p>
            <p className="text-2xs font-medium uppercase tracking-[0.12em] text-slate-500">
              QuickBite Intelligence
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="ml-auto rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <div className="mx-5 mb-3 flex items-center gap-1.5 rounded-md border border-white/5 bg-white/[0.03] px-2 py-1.5">
          <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />
          <span className="demo-label !tracking-[0.06em]">Demo data</span>
          <span className="ml-auto text-2xs text-slate-500">Synthetic</span>
        </div>

        <nav className="flex-1 overflow-y-auto overscroll-contain px-3 pb-4">
          <p className="px-3 pb-2 pt-2 text-2xs font-semibold uppercase tracking-[0.12em] text-slate-500">
            Workspace
          </p>
          <ul className="space-y-0.5">
            {NAV_ITEMS.map((item) => (
              <li key={item.path}>
                <NavLink
                  to={item.path}
                  end={item.path === "/"}
                  onClick={onClose}
                  className={({ isActive }) =>
                    [
                      "sidebar-link",
                      isActive
                        ? "sidebar-link-active border-l-2 border-blue-500"
                        : "",
                    ].join(" ")
                  }
                >
                  <item.icon size={16} strokeWidth={1.9} className="shrink-0" />
                  <span className="truncate">{item.label}</span>
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>

        <div className="border-t border-white/5 px-5 py-4 [@media(max-height:660px)]:hidden">
          <p className="text-2xs text-slate-500">VentureX v3.0</p>
          <p className="mt-0.5 text-2xs text-slate-600">
            Revenue · Products · Marketing
          </p>
        </div>
      </aside>
    </>
  );
}
