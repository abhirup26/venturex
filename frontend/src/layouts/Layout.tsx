import { useEffect, useRef, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";

import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { useSectionReveal } from "@/hooks/useSectionReveal";

const COLLAPSED_KEY = "venturex_sidebar_collapsed";

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(COLLAPSED_KEY) === "1";
  } catch {
    return false;
  }
}

export function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const { pathname } = useLocation();
  const pageRef = useRef<HTMLDivElement | null>(null);

  useSectionReveal(pageRef, pathname);

  useEffect(() => {
    setMobileOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);

  useEffect(() => {
    try {
      window.localStorage.setItem(COLLAPSED_KEY, collapsed ? "1" : "0");
    } catch {
      // Storage can be blocked; the layout still works for this session.
    }
  }, [collapsed]);

  // Stop the page behind the mobile drawer from scrolling while it is open.
  // The drawer is only an overlay below the lg breakpoint, so desktop is untouched.
  useEffect(() => {
    if (!mobileOpen) return;

    const root = document.documentElement;
    const previous = root.style.overflow;
    const phonesOnly = window.matchMedia("(max-width: 1023px)");

    const apply = () => {
      root.style.overflow = phonesOnly.matches ? "hidden" : previous;
    };

    apply();
    phonesOnly.addEventListener("change", apply);

    return () => {
      phonesOnly.removeEventListener("change", apply);
      root.style.overflow = previous;
    };
  }, [mobileOpen]);

  const asideWidth = collapsed ? "lg:pl-[76px]" : "lg:pl-[264px]";

  return (
    <div className="min-h-screen bg-canvas dark:bg-canvas-dark">
      <Sidebar
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((current) => !current)}
      />
      <div className={`flex min-h-screen flex-col transition-[padding] duration-200 ${asideWidth}`}>
        <Topbar onOpenMenu={() => setMobileOpen(true)} collapsed={collapsed} />
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div key={pathname} ref={pageRef} className="page-enter">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}