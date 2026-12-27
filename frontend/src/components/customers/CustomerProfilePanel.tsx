import { useEffect, useState } from "react";
import { Loader2, Pencil, ShieldAlert, Trash2, X } from "lucide-react";

import { ConfirmDialog } from "@/components/common/ConfirmDialog";
import { ErrorPanel, InsightSkeleton } from "@/components/common/States";
import {
  addCustomerNote,
  addCustomerTag,
  deleteCustomerNote,
  deleteCustomerTag,
  updateCustomerProfile,
} from "@/services/customers";
import { riskStyle, segmentColor } from "@/components/customers/customerUi";
import type { CustomerProfile } from "@/types/customers";
import { formatDate, formatINR, formatNumber } from "@/utils/format";

interface CustomerProfilePanelProps {
  customerId: string | null;
  profile: CustomerProfile | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
  onProfileUpdated: () => void;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-line bg-slate-50/60 px-2.5 py-2">
      <p className="text-2xs font-semibold uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-0.5 truncate text-sm font-medium tabular-nums text-ink-900" title={value}>
        {value}
      </p>
    </div>
  );
}

export function CustomerProfilePanel({
  customerId,
  profile,
  loading,
  error,
  onClose,
  onProfileUpdated,
}: CustomerProfilePanelProps) {
  const [editing, setEditing] = useState(false);
  const [draftName, setDraftName] = useState("");
  const [draftEmail, setDraftEmail] = useState("");
  const [draftCityId, setDraftCityId] = useState<number>(0);
  const [savingProfile, setSavingProfile] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [newTagName, setNewTagName] = useState("");
  const [newNoteAuthor, setNewNoteAuthor] = useState("Analyst");
  const [newNote, setNewNote] = useState("");
  const [pendingTag, setPendingTag] = useState<{ id: number; tag: string } | null>(null);
  const [pendingNote, setPendingNote] = useState<{ id: number; author: string; note: string } | null>(null);

  useEffect(() => {
    if (!customerId) return;
    const handler = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [customerId, onClose]);

  const profileId = profile?.customer_id;
  const profileName = profile?.name;
  const profileEmail = profile?.email;
  const profileCityId = profile?.city_id;

  useEffect(() => {
    if (
      profileId === undefined ||
      profileName === undefined ||
      profileEmail === undefined ||
      profileCityId === undefined
    ) {
      return;
    }
    setDraftName(profileName);
    setDraftEmail(profileEmail);
    setDraftCityId(profileCityId);
  }, [profileId, profileName, profileEmail, profileCityId]);

  if (!customerId) return null;
  const id = customerId;

  async function handleSaveProfile() {
    if (!profile) return;
    setSavingProfile(true);
    setActionError(null);
    try {
      const updated = await updateCustomerProfile(
        id,
        { name: draftName, email: draftEmail, city_id: draftCityId }
      );
      onProfileUpdated();
      setEditing(false);
      void updated;
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not save the profile.");
    } finally {
      setSavingProfile(false);
    }
  }

  async function handleAddTag() {
    const tag = newTagName.trim();
    if (!profile || !tag) return;
    setActionError(null);
    try {
      await addCustomerTag(id, tag);
      setNewTagName("");
      onProfileUpdated();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not add the tag.");
    }
  }

  async function handleAddNote() {
    const text = newNote.trim();
    if (!profile || !text) return;
    setActionError(null);
    try {
      await addCustomerNote(id, newNoteAuthor.trim() || "Analyst", text);
      setNewNote("");
      onProfileUpdated();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not add the note.");
    }
  }

  async function confirmDeleteTag() {
    if (!pendingTag) return;
    setActionError(null);
    try {
      await deleteCustomerTag(id, pendingTag.id);
      setPendingTag(null);
      onProfileUpdated();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not remove the tag.");
      setPendingTag(null);
    }
  }

  async function confirmDeleteNote() {
    if (!pendingNote) return;
    setActionError(null);
    try {
      await deleteCustomerNote(id, pendingNote.id);
      setPendingNote(null);
      onProfileUpdated();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : "Could not remove the note.");
      setPendingNote(null);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-label="Customer profile"
    >
      <button
        type="button"
        className="absolute inset-0 bg-slate-900/40"
        onClick={onClose}
        aria-label="Close profile"
      />
      <aside className="relative h-full w-full max-w-[560px] overflow-y-auto bg-white shadow-xl dark:border-x dark:border-white/10 dark:bg-[#111a2b]">
        <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line bg-white px-5 py-4 dark:border-white/10 dark:bg-[#111a2b]">
          <div className="min-w-0">
            <p className="text-2xs font-medium uppercase tracking-[0.1em] text-slate-400">
              Customer profile
            </p>
            <h2 className="truncate text-[17px] font-semibold tracking-tight text-ink-900 dark:text-ink-100">
              {profile?.name ?? customerId}
            </h2>
            <p className="mt-0.5 text-2xs text-slate-500 dark:text-slate-400">
              {profile ? `${profile.customer_id} · ${profile.city}` : customerId}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="btn-quiet -mr-1 px-2"
            aria-label="Close profile"
          >
            <X size={18} />
          </button>
        </header>

        <div className="space-y-4 px-5 py-4">
          {loading && !profile && (
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <Loader2 size={14} className="animate-spin" /> Loading profile…
            </div>
          )}
          {loading && !profile && <InsightSkeleton />}
          {error && !profile && <ErrorPanel message={error} compact />}
          {actionError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300"
            >
              {actionError}
            </div>
          )}

          {profile && (
            <>
              <section className="flex flex-wrap items-center gap-1.5">
                {profile.window.rfm_segment ? (
                  <span
                    className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-2xs font-semibold text-white"
                    style={{ backgroundColor: segmentColor(profile.window.rfm_segment) }}
                  >
                    {profile.window.rfm_segment}
                  </span>
                ) : (
                  <span className="badge border border-line bg-slate-50 text-slate-500">
                    Not scored in this window
                  </span>
                )}
                {profile.risk.level && (
                  <span className={`badge border ${riskStyle(profile.risk.level)}`}>
                    {profile.risk.level} inactivity risk
                  </span>
                )}
                {profile.window.rfm_code && <span className="chip">RFM {profile.window.rfm_code}</span>}
              </section>

              {editing ? (
                <section className="space-y-3 rounded-lg border border-line bg-canvas/60 p-3 dark:border-white/10 dark:bg-white/[0.03]">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    Edit profile
                  </h3>
                  <label className="block">
                    <span className="mb-1 block text-2xs font-medium text-slate-500">Name</span>
                    <input
                      id="profile-name"
                      value={draftName}
                      onChange={(event) => setDraftName(event.target.value)}
                      className="input-field w-full"
                    />
                  </label>
                  <label className="block">
                    <span className="mb-1 block text-2xs font-medium text-slate-500">Email</span>
                    <input
                      id="profile-email"
                      type="email"
                      value={draftEmail}
                      onChange={(event) => setDraftEmail(event.target.value)}
                      className="input-field w-full"
                    />
                  </label>
                  <label className="block">
                    <span className="mb-1 block text-2xs font-medium text-slate-500">City ID</span>
                    <input
                      id="profile-city"
                      type="number"
                      value={Number.isFinite(draftCityId) ? draftCityId : 0}
                      onChange={(event) => setDraftCityId(Number(event.target.value))}
                      className="input-field w-full"
                    />
                  </label>
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => setEditing(false)}
                      disabled={savingProfile}
                    >
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="btn"
                      onClick={handleSaveProfile}
                      disabled={savingProfile}
                    >
                      {savingProfile && <Loader2 size={14} className="animate-spin" />}
                      Save changes
                    </button>
                  </div>
                </section>
              ) : (
                <div className="flex justify-end">
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setEditing(true)}
                  >
                    <Pencil size={14} />
                    Edit profile
                  </button>
                </div>
              )}

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Identity
                </h3>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Customer ID" value={profile.customer_id} />
                  <Stat label="City" value={profile.city} />
                  <Stat label="Registered" value={formatDate(profile.signup_date)} />
                  <Stat label="Email (synthetic)" value={profile.email} />
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Selected window
                </h3>
                <p className="mt-0.5 text-2xs text-slate-400">
                  {formatDate(profile.window.start)} – {formatDate(profile.window.end)}
                </p>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Orders" value={formatNumber(profile.window.orders)} />
                  <Stat label="Spend" value={formatINR(profile.window.revenue)} />
                  <Stat
                    label="Days since last order"
                    value={
                      profile.window.recency_days === null
                        ? "—"
                        : formatNumber(profile.window.recency_days)
                    }
                  />
                  <Stat
                    label="RFM scores (R/F/M)"
                    value={
                      profile.window.r_score === null
                        ? "—"
                        : `${profile.window.r_score} / ${profile.window.f_score} / ${profile.window.m_score}`
                    }
                  />
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Lifetime (all recorded orders)
                </h3>
                <div className="mt-2 grid grid-cols-2 gap-2">
                  <Stat label="Total orders" value={formatNumber(profile.lifetime.orders)} />
                  <Stat label="Total spending" value={formatINR(profile.lifetime.revenue)} />
                  <Stat label="Average order value" value={formatINR(profile.lifetime.avg_order_value)} />
                  <Stat label="Last order" value={formatDate(profile.lifetime.last_order_date)} />
                </div>
              </section>

              <section>
                <h3 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  <ShieldAlert size={12} /> Why this risk level
                </h3>
                <ul className="mt-2 space-y-1">
                  {profile.risk.reasons.length === 0 && (
                    <li className="text-2xs text-slate-500">
                      This customer has no completed order in the window, so no risk rule was
                      applied.
                    </li>
                  )}
                  {profile.risk.reasons.map((reason, index) => (
                    <li
                      key={index}
                      className="flex items-start gap-1.5 text-2xs leading-relaxed text-slate-600"
                    >
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                      {reason}
                    </li>
                  ))}
                </ul>
                <p className="mt-1.5 text-2xs text-slate-400">
                  Inactivity-based rule, not confirmed churn and not a machine-learning prediction.
                </p>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Tags
                </h3>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  {profile.tags.length === 0 && (
                    <span className="text-2xs text-slate-400">No tags yet.</span>
                  )}
                  {profile.tags.map((entry) => (
                    <span
                      key={entry.id}
                      className="inline-flex items-center gap-1 rounded-md border border-line bg-surface px-2 py-0.5 text-2xs text-slate-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-slate-300"
                    >
                      {entry.tag}
                      <button
                        type="button"
                        aria-label={`Remove tag ${entry.tag}`}
                        className="text-slate-400 hover:text-red-600"
                        onClick={() => setPendingTag({ id: entry.id, tag: entry.tag })}
                      >
                        <X size={11} />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="mt-2 flex gap-1.5">
                  <input
                    aria-label="New customer tag"
                    value={newTagName}
                    onChange={(event) => setNewTagName(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") void handleAddTag();
                    }}
                    placeholder="New customer tag"
                    className="input-field h-8 flex-1 text-xs"
                  />
                  <button
                    type="button"
                    className="btn-secondary h-8"
                    onClick={handleAddTag}
                    disabled={!newTagName.trim()}
                  >
                    Add tag
                  </button>
                </div>
              </section>

              <section>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Notes
                </h3>
                <ul className="mt-2 space-y-1.5">
                  {profile.notes.length === 0 && (
                    <li className="text-2xs text-slate-400">No notes yet.</li>
                  )}
                  {profile.notes.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-start justify-between gap-2 rounded-md border border-line/70 px-2 py-1.5"
                    >
                      <div className="min-w-0">
                        <p className="text-2xs text-slate-500">
                          {entry.author} · {formatDate(entry.created_at)}
                        </p>
                        <p className="text-2xs leading-relaxed text-slate-600 dark:text-slate-300">
                          {entry.note}
                        </p>
                      </div>
                      <button
                        type="button"
                        aria-label="Delete note"
                        className="shrink-0 text-slate-400 hover:text-red-600"
                        onClick={() =>
                          setPendingNote({ id: entry.id, author: entry.author, note: entry.note })
                        }
                      >
                        <Trash2 size={13} />
                      </button>
                    </li>
                  ))}
                </ul>
                <div className="mt-2 space-y-1.5">
                  <div className="flex gap-1.5">
                    <input
                      aria-label="Note author"
                      value={newNoteAuthor}
                      onChange={(event) => setNewNoteAuthor(event.target.value)}
                      placeholder="Note author"
                      className="input-field h-8 w-32 text-xs"
                    />
                    <input
                      aria-label="New customer note"
                      value={newNote}
                      onChange={(event) => setNewNote(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") void handleAddNote();
                      }}
                      placeholder="New customer note"
                      className="input-field h-8 flex-1 text-xs"
                    />
                    <button
                      type="button"
                      className="btn-secondary h-8"
                      onClick={handleAddNote}
                      disabled={!newNote.trim()}
                    >
                      Add note
                    </button>
                  </div>
                </div>
              </section>

              <p className="border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
                {profile.note}
              </p>
            </>
          )}
        </div>
      </aside>

      <ConfirmDialog
        open={pendingTag !== null}
        title="Delete this tag?"
        message={pendingTag ? `Remove the tag "${pendingTag.tag}" from this customer?` : ""}
        confirmLabel="Delete tag"
        onConfirm={confirmDeleteTag}
        onCancel={() => setPendingTag(null)}
      />
      <ConfirmDialog
        open={pendingNote !== null}
        title="Delete this note?"
        message={
          pendingNote
            ? `Remove the note from ${pendingNote.author}? This cannot be undone.`
            : ""
        }
        confirmLabel="Delete note"
        onConfirm={confirmDeleteNote}
        onCancel={() => setPendingNote(null)}
      />
    </div>
  );
}