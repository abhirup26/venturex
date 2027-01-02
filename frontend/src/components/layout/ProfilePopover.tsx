import { Link, useNavigate } from "react-router-dom";
import { LayoutDashboard, LogOut, Settings } from "lucide-react";

import { useAuth } from "@/context/auth-context";

export function ProfilePopover({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const { user, signOut } = useAuth();
  const role = user?.role ? user.role.replace(/_/g, " ") : "Demo workspace";

  async function logout() {
    await signOut();
    onClose();
    navigate("/login", { replace: true });
  }

  return (
    <div className="vx-popover absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-line bg-surface p-2 shadow-pop max-sm:right-4 max-sm:mt-1">
      <div className="rounded-lg bg-canvas px-3 py-2.5">
        <p className="text-sm font-semibold text-ink-900">{user?.username ?? "VentureX user"}</p>
        <p className="text-xs capitalize text-slate-500">{role}</p>
      </div>
      <div className="mt-1.5 space-y-0.5">
        <Link
          to="/"
          onClick={onClose}
          className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-ink-700 transition-colors hover:bg-blue-50 hover:text-blue-700 dark:hover:bg-white/5 dark:hover:text-slate-100"
        >
          <LayoutDashboard size={15} className="text-slate-400" />
          Overview
        </Link>
        <Link
          to="/settings"
          onClick={onClose}
          className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-ink-700 transition-colors duration-150 hover:bg-slate-50 dark:hover:bg-white/5"
        >
          <Settings size={15} className="text-slate-400" />
          Settings
        </Link>
        <button
          type="button"
          onClick={logout}
          className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm text-red-600 transition-colors duration-150 hover:bg-red-50 dark:hover:bg-red-500/10"
        >
          <LogOut size={15} className="text-red-500" />
          Sign out
        </button>
      </div>
      <p className="px-3 pb-2 pt-2 text-2xs text-slate-400">
        All data is synthetic demo data.
      </p>
    </div>
  );
}
