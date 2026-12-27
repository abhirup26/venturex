import { Link, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";

import { useAuth } from "@/context/auth-context";

export function AccessDeniedPage() {
  const { user } = useAuth();
  const location = useLocation();

  return (
    <div className="mx-auto flex min-h-[60vh] max-w-md flex-col items-center justify-center gap-3 px-4 py-16 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-red-50 text-red-600">
        <ShieldAlert size={24} />
      </span>
      <h2 className="text-xl font-semibold tracking-tight text-ink-900">Access denied</h2>
      <p className="text-sm leading-relaxed text-slate-500 dark:text-slate-400">
        Your role ({(user?.role ?? "unknown").replace(/_/g, " ")}) does not allow
        opening this page. Ask an administrator if you need access to this area.
      </p>
      <div className="mt-2 flex flex-wrap justify-center gap-2">
        <Link to="/" className="btn-primary">
          Go to Overview
        </Link>
        <Link to="/login" className="btn-ghost">
          Sign in as another user
        </Link>
      </div>
      <p className="text-2xs text-slate-400">
        You tried to open {location.pathname}
      </p>
    </div>
  );
}