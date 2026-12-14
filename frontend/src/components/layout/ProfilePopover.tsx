import { Link } from "react-router-dom";
import { LayoutDashboard, Settings } from "lucide-react";

export function ProfilePopover({ onClose }: { onClose: () => void }) {
  return (
    <div className="absolute right-0 top-full z-50 mt-2 w-64 rounded-xl border border-line bg-white p-2 shadow-pop max-sm:right-4 max-sm:mt-1">
      <div className="rounded-lg bg-canvas px-3 py-2.5">
        <p className="text-sm font-semibold text-ink-900">VentureX Analyst</p>
        <p className="text-xs text-slate-500">Demo workspace · read-only data</p>
      </div>
      <div className="mt-1.5 space-y-0.5">
        <Link
          to="/"
          onClick={onClose}
          className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-ink-700 hover:bg-slate-50"
        >
          <LayoutDashboard size={15} className="text-slate-400" />
          Overview
        </Link>
        <Link
          to="/settings"
          onClick={onClose}
          className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-ink-700 hover:bg-slate-50"
        >
          <Settings size={15} className="text-slate-400" />
          Settings
        </Link>
      </div>
      <p className="px-3 pb-2 pt-2 text-2xs text-slate-400">
        All data is synthetic demo data.
      </p>
    </div>
  );
}
