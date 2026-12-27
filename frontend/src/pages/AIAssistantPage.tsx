import { useState } from "react";
import { Loader2, Sparkles } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";

interface AskResult {
  answer?: string;
  metrics?: unknown;
  note?: string;
}

export default function AIAssistantPage() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    if (question.trim().length < 3) {
      setError("Enter a business question with at least 3 characters.");
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const data = await postJson<AskResult>("/ai/ask", { question: question.trim() });
      setResult(data);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-ink-900">Business AI Assistant</h2>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Ask a question about revenue, customers, products or marketing. Answers use live database metrics.
        </p>
      </div>

      <form onSubmit={ask} className="card flex flex-col gap-2 p-4 sm:flex-row">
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
        <button className="btn-primary disabled:opacity-60" type="submit" disabled={loading}>
          {loading ? <Loader2 size={15} className="animate-spin" /> : <Sparkles size={15} />}
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>

      {error && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      {result && (
        <section className="card space-y-3 p-4">
          <h3 className="section-title">Answer</h3>
          <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300">{result.answer}</p>
          {result.metrics != null && (
            <div>
              <p className="mb-1 text-2xs font-semibold uppercase tracking-wider text-slate-400">
                Supporting metrics
              </p>
              <pre className="max-h-80 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:text-slate-300">
                {JSON.stringify(result.metrics, null, 2)}
              </pre>
            </div>
          )}
          {result.note && <p className="text-xs text-slate-500 dark:text-slate-400">{result.note}</p>}
        </section>
      )}
    </div>
  );
}
