import { useCallback, useEffect, useState } from "react";
import { Loader2, RefreshCw } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { errorMessage, getJson, http } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { ALL_ROLES, roleLabel } from "@/lib/permissions";

interface UserItem {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
}

const ROLES = ALL_ROLES;

export default function UserManagementPage() {
  const { user, canManageUsers } = useAuth();
  const [items, setItems] = useState<UserItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    getJson<{ items: UserItem[] }>("/auth/users", undefined, signal)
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

  async function changeRole(item: UserItem, role: string) {
    if (role === item.role) return;
    setBusyId(item.id);
    setError(null);
    setNotice(null);
    try {
      await http.put(`/auth/users/${item.id}/role`, { role });
      setItems((previous) =>
        previous.map((user) => (user.id === item.id ? { ...user, role } : user))
      );
      setNotice(`${item.username} is now ${role.replace(/_/g, " ")}.`);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink-900">User Management</h2>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            View workspace accounts and change roles. Admin access only.
          </p>
        </div>
        <button type="button" onClick={() => load()} disabled={loading} className="btn-ghost disabled:opacity-60">
          {loading ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
          Refresh
        </button>
      </div>

      {notice && (
        <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          {notice}
        </p>
      )}

      <section className="card overflow-hidden">
        {loading && items.length === 0 ? (
          <div className="flex items-center gap-2 p-5 text-sm text-slate-500 dark:text-slate-400">
            <Loader2 size={16} className="animate-spin" /> Loading users…
          </div>
        ) : error && items.length === 0 ? (
          <div className="p-5">
            <ErrorPanel message={error} onRetry={() => load()} />
          </div>
        ) : items.length === 0 ? (
          <EmptyPanel message="No user accounts were found." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[620px] text-left text-xs">
              <thead className="bg-slate-50 text-2xs uppercase tracking-wider text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="px-4 py-2.5">Username</th>
                  <th className="px-4 py-2.5">Email</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Role</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/70">
                {items.map((user) => (
                  <tr key={user.id}>
                    <td className="px-4 py-2.5 font-medium text-ink-900">{user.username}</td>
                    <td className="px-4 py-2.5 text-slate-600 dark:text-slate-300">{user.email}</td>
                    <td className="px-4 py-2.5">
                      <span
                        className={[
                          "badge",
                          user.is_active ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500 dark:text-slate-400",
                        ].join(" ")}
                      >
                        {user.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      <label className="sr-only" htmlFor={`role-${user.id}`}>
                        Role for {user.username}
                      </label>
                      <select
                        id={`role-${user.id}`}
                        value={user.role}
                        disabled={busyId === user.id || !canManageUsers}
                        onChange={(event) => changeRole(user, event.target.value)}
                        className="select-field w-[180px]"
                      >
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role.replace(/_/g, " ")}
                          </option>
                        ))}
                      </select>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {!canManageUsers && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          Your role ({roleLabel(user?.role)}) can view accounts but cannot change
          roles. Only admins and above can change a role.
        </p>
      )}

      {error && items.length > 0 && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}
