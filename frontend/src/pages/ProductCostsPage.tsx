import { useCallback, useEffect, useState } from "react";
import { Loader2, Plus, RefreshCw, Trash2 } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson, http, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { roleLabel } from "@/lib/permissions";

interface CostItem {
  id: number;
  product_id: string;
  purchase_cost: number;
  manufacturing_cost: number;
  shipping_cost: number;
  tax_cost: number;
  other_cost: number;
  total_cost: number;
}

const EMPTY_FORM = {
  product_id: "",
  purchase_cost: 0,
  manufacturing_cost: 0,
  shipping_cost: 0,
  tax_cost: 0,
  other_cost: 0,
};

export default function ProductCostsPage() {
  const { user, canManageProductCosts, canDeleteProductCosts } = useAuth();
  const [items, setItems] = useState<CostItem[]>([]);
  const [form, setForm] = useState(EMPTY_FORM);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    getJson<{ items: CostItem[] }>("/product-costs", undefined, signal)
      .then((data) => {
        if (!signal?.aborted) setItems(data.items ?? []);
      })
      .catch((reason: unknown) => {
        if (signal?.aborted) return;
        setError(errorMessage(reason));
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false);
      });
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!form.product_id.trim()) {
      setError("Product ID is required.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await postJson("/product-costs", { ...form, product_id: form.product_id.trim() });
      setForm(EMPTY_FORM);
      setNotice("Product cost entry added.");
      load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function remove(item: CostItem) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await http.delete(`/product-costs/${item.id}`);
      setNotice(`Removed the cost entry for ${item.product_id}.`);
      load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">Product Costs</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Manage cost inputs used for profitability analysis. Analysts can view; managers and admins can edit.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      {!canManageProductCosts && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Your role ({roleLabel(user?.role)}) can read product costs but cannot add
          or change them. Managers and above can edit costs.
        </p>
      )}

      <form
        onSubmit={create}
        className="card grid grid-cols-1 gap-3 p-4 sm:grid-cols-3 lg:grid-cols-7"
        style={{ display: canManageProductCosts ? undefined : "none" }}
      >
        <div>
          <label htmlFor="cost-product" className="text-xs font-medium text-slate-600 dark:text-slate-300">
            Product ID
          </label>
          <input
            id="cost-product"
            className="input-field mt-1"
            placeholder="e.g. PROD-005"
            value={form.product_id}
            onChange={(event) => setForm({ ...form, product_id: event.target.value })}
          />
        </div>
        {(
          [
            ["purchase_cost", "Purchase"],
            ["manufacturing_cost", "Manufacturing"],
            ["shipping_cost", "Shipping"],
            ["tax_cost", "Tax"],
            ["other_cost", "Other"],
          ] as const
        ).map(([key, label]) => (
          <div key={key}>
            <label htmlFor={`cost-${key}`} className="text-xs font-medium text-slate-600 dark:text-slate-300">
              {label}
            </label>
            <input
              id={`cost-${key}`}
              className="input-field mt-1"
              type="number"
              min={0}
              step="0.01"
              value={form[key]}
              onChange={(event) => setForm({ ...form, [key]: Number(event.target.value) })}
            />
          </div>
        ))}
        <div className="flex items-end">
          {canManageProductCosts && (
            <button
              type="submit"
              className="btn-primary w-full disabled:opacity-60"
              disabled={busy}
            >
              {busy ? <Loader2 size={14} className="animate-spin" /> : <Plus size={14} />}
              Add cost
            </button>
          )}
        </div>
      </form>

      {!canDeleteProductCosts && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Only admins can delete a cost entry.
        </p>
      )}

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </p>
      )}

      <section className="card overflow-hidden">
        {loading && items.length === 0 ? (
          <div className="flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin" /> Loading product costs…
          </div>
        ) : error ? (
          <div className="p-5">
            <ErrorPanel message={error} onRetry={() => load()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyPanel message="No product cost entries exist yet. Add one with the form above." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-xs">
              <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Product</th>
                  <th className="px-4 py-2.5">Purchase</th>
                  <th className="px-4 py-2.5">Manufacturing</th>
                  <th className="px-4 py-2.5">Shipping</th>
                  <th className="px-4 py-2.5">Tax</th>
                  <th className="px-4 py-2.5">Other</th>
                  <th className="px-4 py-2.5">Total</th>
                  <th className="px-4 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-2.5 font-medium text-ink-900">{item.product_id}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">{item.purchase_cost}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">{item.manufacturing_cost}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">{item.shipping_cost}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">{item.tax_cost}</td>
                    <td className="px-4 py-2.5 tabular-nums text-slate-600 dark:text-slate-300">{item.other_cost}</td>
                    <td className="px-4 py-2.5 font-semibold tabular-nums text-ink-900">{item.total_cost}</td>
                    <td className="px-4 py-2.5">
                      <button
                        type="button"
                        onClick={() => remove(item)}
                        disabled={busy || !canDeleteProductCosts}
                        className="btn-ghost h-7 px-2 text-2xs text-red-600 disabled:opacity-50"
                      >
                        <Trash2 size={12} /> Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
