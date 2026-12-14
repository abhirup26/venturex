import { Link } from "react-router-dom";
import { ArrowLeft, Compass } from "lucide-react";

export function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-white text-slate-400 shadow-card">
        <Compass size={22} />
      </span>
      <p className="mt-4 text-2xs font-semibold uppercase tracking-[0.12em] text-slate-400">
        404
      </p>
      <h2 className="mt-1 text-xl font-semibold tracking-tight text-ink-900">
        Page not found
      </h2>
      <p className="mt-1.5 max-w-sm text-sm text-slate-500">
        This route does not exist in the VentureX workspace. Return to the overview to
        continue.
      </p>
      <Link to="/" className="btn-primary mt-5">
        <ArrowLeft size={15} />
        Back to Overview
      </Link>
    </div>
  );
}
