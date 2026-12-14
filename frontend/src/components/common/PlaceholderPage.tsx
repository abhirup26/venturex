import { Link } from "react-router-dom";
import type { LucideIcon } from "lucide-react";
import { ArrowLeft, CheckCircle2 } from "lucide-react";

interface PlaceholderPageProps {
  title: string;
  description: string;
  icon: LucideIcon;
  planned: string[];
}

export function PlaceholderPage({
  title,
  description,
  icon: Icon,
  planned,
}: PlaceholderPageProps) {
  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-6 flex flex-wrap items-center gap-2">
        <span className="badge bg-slate-100 text-slate-500">Not yet implemented</span>
      </div>

      <div className="card p-6 sm:p-8">
        <div className="flex items-start gap-4">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#0B1B33] text-white">
            <Icon size={20} />
          </span>
          <div className="min-w-0">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900">
              {title}
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
              {description}
            </p>
          </div>
        </div>

        <div className="mt-6 rounded-lg border border-dashed border-line bg-canvas/60 p-4">
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Planned for this module
          </p>
          <ul className="mt-3 space-y-2">
            {planned.map((item) => (
              <li key={item} className="flex items-start gap-2 text-sm text-ink-700">
                <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-slate-300" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-400">
            This module is a placeholder in the current build; everything it will configure
            is read from the backend today.
          </p>
          <Link to="/" className="btn-primary">
            <ArrowLeft size={15} />
            Back to Overview
          </Link>
        </div>
      </div>
    </div>
  );
}
