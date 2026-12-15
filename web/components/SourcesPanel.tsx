"use client";

import { useCallback, useEffect, useState } from "react";
import { api, fmtDate, type ArticleRow } from "@/lib/api";

type Kind = "url" | "rss" | "text";
const TABS: { kind: Kind; label: string; hint: string }[] = [
  { kind: "url", label: "Link", hint: "https://… any news article" },
  { kind: "rss", label: "RSS feed", hint: "https://… a feed; its 10 newest items are added" },
  { kind: "text", label: "Paste", hint: "Paste an article. The first line is its title." },
];

const STATUS: Record<ArticleRow["status"], string> = {
  queued: "bg-stone-200 text-stone-700",
  processing: "bg-amber-100 text-amber-900 animate-pulse",
  done: "bg-emerald-100 text-emerald-900",
  failed: "bg-red-100 text-red-800",
};

export function SourcesPanel({ workspace, readonly, onChange }: { workspace: string; readonly: boolean; onChange?: () => void }) {
  const [kind, setKind] = useState<Kind>("url");
  const [value, setValue] = useState("");
  const [source, setSource] = useState("");
  const [date, setDate] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [rows, setRows] = useState<ArticleRow[]>([]);

  const load = useCallback(async () => {
    try {
      setRows(await api.articles(workspace));
    } catch {
      /* keep the last list */
    }
  }, [workspace]);

  useEffect(() => {
    load();
  }, [load]);

  const pending = rows.some((r) => r.status === "queued" || r.status === "processing");
  useEffect(() => {
    if (!pending) {
      onChange?.();
      return;
    }
    const t = setInterval(load, 2000);
    return () => clearInterval(t);
  }, [pending, load, onChange]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy(true);
    setNote(null);
    try {
      const res = await api.addSource(workspace, {
        kind,
        value: value.trim(),
        ...(kind === "text" ? { source: source || undefined, published_at: date || undefined } : {}),
      });
      const parts = [];
      if (res.added.length) parts.push(`${res.added.length} added`);
      if (res.skipped.length) parts.push(`${res.skipped.length} already here`);
      if (res.errors.length) parts.push(`${res.errors.length} could not be read`);
      setNote({ ok: res.added.length > 0, text: parts.join(", ") + (res.errors[0] ? ` (${res.errors[0]})` : "") });
      if (res.added.length) setValue("");
      await load();
    } catch (err) {
      setNote({ ok: false, text: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-stone-200 bg-white">
      <div className="border-b border-stone-200 p-4">
        <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Sources</p>
        {readonly ? (
          <p className="mt-2 text-sm text-stone-600">
            The demo desk holds 609 articles from Sep to Dec 2023 and is read-only. Start your own desk to add news.
          </p>
        ) : (
          <form onSubmit={submit} className="mt-3 space-y-2">
            <div className="flex gap-1 rounded-md bg-stone-100 p-1 text-xs">
              {TABS.map((t) => (
                <button
                  type="button"
                  key={t.kind}
                  onClick={() => setKind(t.kind)}
                  className={`flex-1 rounded px-2 py-1 ${kind === t.kind ? "bg-white font-semibold text-stone-900 shadow-sm" : "text-stone-500"}`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            {kind === "text" ? (
              <>
                <textarea
                  value={value}
                  onChange={(e) => setValue(e.target.value)}
                  rows={6}
                  placeholder={TABS[2].hint}
                  className="w-full rounded-md border border-stone-300 px-3 py-2 text-sm outline-none focus:border-amber-500"
                />
                <div className="flex gap-2">
                  <input
                    value={source}
                    onChange={(e) => setSource(e.target.value)}
                    placeholder="Outlet (optional)"
                    className="min-w-0 flex-1 rounded-md border border-stone-300 px-3 py-1.5 text-sm outline-none focus:border-amber-500"
                  />
                  <input
                    type="date"
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                    className="rounded-md border border-stone-300 px-2 py-1.5 font-mono text-xs outline-none focus:border-amber-500"
                  />
                </div>
              </>
            ) : (
              <input
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder={TABS.find((t) => t.kind === kind)!.hint}
                className="w-full rounded-md border border-stone-300 px-3 py-2 text-sm outline-none focus:border-amber-500"
              />
            )}
            <button
              disabled={busy}
              className="w-full rounded-md bg-stone-900 py-2 text-sm font-semibold text-white hover:bg-stone-700 disabled:opacity-50"
            >
              {busy ? "Reading…" : "Add to the graph"}
            </button>
            {note && <p className={`text-xs ${note.ok ? "text-emerald-800" : "text-red-700"}`}>{note.text}</p>}
          </form>
        )}
      </div>
      {!readonly && (
        <ul className="max-h-[420px] divide-y divide-stone-100 overflow-y-auto">
          {rows.map((r) => (
            <li key={r.id} className="px-4 py-3 text-sm">
              <div className="flex items-center gap-2">
                <span className={`rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${STATUS[r.status]}`}>{r.status}</span>
                <span className="truncate font-mono text-xs text-stone-500">
                  {r.source} · {fmtDate(r.published_at)}
                </span>
              </div>
              <p className="mt-1 line-clamp-2 text-stone-800">{r.title}</p>
              {r.status === "done" && (
                <p className="mt-0.5 font-mono text-[11px] text-stone-400">
                  {r.entities} entities · {r.relations} facts
                </p>
              )}
              {r.status === "failed" && (
                <p className="mt-1 text-xs text-red-700">
                  {r.error}{" "}
                  <button onClick={() => api.retry(workspace, r.id).then(load)} className="underline">
                    retry
                  </button>
                </p>
              )}
            </li>
          ))}
          {!rows.length && <li className="px-4 py-6 text-center text-sm text-stone-500">No sources yet. Add a link or a feed above.</li>}
        </ul>
      )}
    </div>
  );
}
