import { useEffect, useRef, useState } from "react";
import { Loader2, RotateCcw, Sparkles } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";

interface AskResult {
  question?: string;
  answer?: string;
  metrics?: Record<string, unknown> | null;
  evidence?: string[];
  period?: { start?: string; end?: string };
  note?: string;
}

interface Turn {
  id: number;
  question: string;
  pending: boolean;
  answer?: string;
  metrics?: Record<string, unknown> | null;
  evidence?: string[];
  note?: string;
  error?: string;
}

const SUGGESTIONS = [
  "What is the total revenue?",
  "Which city has the best sales performance?",
  "Which product has the highest profit?",
  "How many customers are at risk of churn?",
];

function metricLabel(key: string): string {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function metricValue(value: unknown): string {
  if (typeof value === "number") {
    return value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
  }
  if (value == null) return "—";
  return String(value);
}

export default function AIAssistantPage() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [error, setError] = useState<string | null>(null);
  const nextId = useRef(1);
  const scrollRef = useRef<HTMLDivElement>(null);

  const pending = turns.some((turn) => turn.pending);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [turns]);

  function reset() {
    setTurns([]);
    setQuestion("");
    setError(null);
  }

  async function askQuestion(raw: string) {
    const text = raw.trim();
    if (text.length < 3) {
      setError("Enter a business question with at least 3 characters.");
      return;
    }
    setError(null);
    setQuestion("");
    const id = nextId.current++;
    setTurns((current) => [...current, { id, question: text, pending: true }]);

    try {
      const data = await postJson<AskResult>("/ai/ask", { question: text });
      setTurns((current) =>
        current.map((turn) =>
          turn.id === id
            ? {
                ...turn,
                pending: false,
                answer: data.answer,
                metrics: data.metrics ?? null,
                evidence: data.evidence,
                note: data.note,
              }
            : turn
        )
      );
    } catch (reason) {
      setTurns((current) =>
        current.map((turn) =>
          turn.id === id
            ? { ...turn, pending: false, error: errorMessage(reason) }
            : turn
        )
      );
    }
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    void askQuestion(question);
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <title>Business AI Assistant | VentureX</title>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900 dark:text-ink-50">
            Business AI Assistant
          </h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Ask a question about revenue, customers, products or marketing. Answers use live database metrics.
          </p>
        </div>
        {turns.length > 0 && (
          <button type="button" className="btn-secondary" onClick={reset}>
            <RotateCcw size={14} />
            New conversation
          </button>
        )}
      </div>

      <section className="card flex h-[560px] flex-col overflow-hidden" aria-label="Conversation">
        <div
          ref={scrollRef}
          className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-5"
          aria-live="polite"
          aria-busy={pending}
        >
          {turns.length === 0 && (
            <div className="flex h-full flex-col items-center justify-center text-center">
              <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-blue-600/10 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
                <Sparkles size={20} strokeWidth={2} />
              </span>
              <h3 className="text-sm font-semibold text-ink-900 dark:text-ink-50">
                Ask a business question
              </h3>
              <p className="mt-1 max-w-md text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                Answers are calculated from the VentureX database and include the metrics behind each result.
              </p>
              <div className="mt-4 grid w-full max-w-xl grid-cols-1 gap-2 sm:grid-cols-2">
                {SUGGESTIONS.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => void askQuestion(suggestion)}
                    className="rounded-lg border border-line bg-[var(--vx-surface)] px-3 py-2.5 text-left text-xs font-medium text-slate-600 transition-colors hover:border-blue-400 hover:text-blue-700 dark:text-slate-300 dark:hover:border-blue-500 dark:hover:text-blue-300"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          )}

          {turns.map((turn) => (
            <div key={turn.id} className="space-y-3">
              <div className="flex justify-end">
                <div className="max-w-[85%] rounded-xl rounded-br-sm bg-blue-600 px-3.5 py-2 text-sm text-white shadow-sm">
                  {turn.question}
                </div>
              </div>

              <div className="flex gap-3">
                <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-600/10 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
                  {turn.pending ? (
                    <Loader2 size={15} className="animate-spin" />
                  ) : (
                    <Sparkles size={15} strokeWidth={2} />
                  )}
                </span>
                <div className="min-w-0 flex-1 rounded-xl rounded-tl-sm border border-line bg-canvas/60 px-4 py-3 dark:bg-white/[0.03]">
                  {turn.pending && (
                    <p role="status" className="text-sm text-slate-500 dark:text-slate-400">
                      Thinking…
                    </p>
                  )}

                  {turn.error && (
                    <p role="alert" className="text-sm text-red-700 dark:text-red-400">
                      {turn.error}
                    </p>
                  )}

                  {turn.answer && (
                    <div className="space-y-3">
                      <div>
                        <h3 className="section-title mb-1">Answer</h3>
                        <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-200">
                          {turn.answer}
                        </p>
                      </div>

                      {turn.metrics && Object.keys(turn.metrics).length > 0 && (
                        <div>
                          <p className="mb-1.5 text-2xs font-semibold uppercase tracking-wider text-slate-400">
                            Supporting metrics
                          </p>
                          <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                            {Object.entries(turn.metrics).map(([key, value]) => (
                              <div
                                key={key}
                                className="rounded-lg border border-line bg-[var(--vx-surface)] px-3 py-2"
                              >
                                <dt className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                                  {metricLabel(key)}
                                </dt>
                                <dd className="mt-0.5 truncate text-sm font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                                  {metricValue(value)}
                                </dd>
                              </div>
                            ))}
                          </dl>
                        </div>
                      )}

                      {turn.evidence && turn.evidence.length > 0 && (
                        <div>
                          <p className="mb-1 text-2xs font-semibold uppercase tracking-wider text-slate-400">
                            Evidence
                          </p>
                          <ul className="list-disc space-y-0.5 pl-4 text-xs text-slate-600 dark:text-slate-300">
                            {turn.evidence.map((line) => (
                              <li key={line}>{line}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {turn.note && (
                        <p className="border-t border-line pt-2 text-2xs text-slate-400 dark:text-slate-500">
                          {turn.note}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="border-t border-line p-3 sm:p-4">
          <div className="flex flex-col gap-2 sm:flex-row">
            <label className="sr-only" htmlFor="ai-question">
              Business question
            </label>
            <input
              id="ai-question"
              className="input-field flex-1"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Ask a business question"
              aria-label="Business question"
            />
            <button
              className="btn-primary disabled:opacity-60"
              type="submit"
              disabled={pending}
            >
              {pending ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
              {pending ? "Thinking…" : "Ask"}
            </button>
          </div>
          {error && (
            <p
              role="alert"
              className="mt-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300"
            >
              {error}
            </p>
          )}
        </form>
      </section>
    </div>
  );
}
