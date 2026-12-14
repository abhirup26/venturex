import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";

import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";

export function Layout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    setMobileOpen(false);
    window.scrollTo(0, 0);
  }, [pathname]);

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

  return (
    <div className="min-h-screen bg-canvas">
      <Sidebar open={mobileOpen} onClose={() => setMobileOpen(false)} />
      <div className="flex min-h-screen flex-col lg:pl-[264px]">
        <Topbar onOpenMenu={() => setMobileOpen(true)} />
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
