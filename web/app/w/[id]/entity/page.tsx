"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useState } from "react";
import { EntityPicker } from "@/components/EntityPicker";
import { Header } from "@/components/Header";
import { api, entityHref, fmtDate, relLabel, type Connection, type EntityBrief, type WorkspaceInfo } from "@/lib/api";

function Fact({ c, workspace, self }: { c: Connection; workspace: string; self: string }) {
  const [subject, object] = c.direction === "out" ? [self, c.other.name] : [c.other.name, self];
  return (
    <li className="rounded-lg border border-stone-200 bg-white p-4">
      <div className="flex flex-wrap items-baseline gap-x-2 text-stone-900">
        <span className={c.direction === "in" ? "font-semibold" : ""}>
          {c.direction === "in" ? <Link href={entityHref(workspace, c.other.id)} className="hover:underline">{subject}</Link> : subject}
        </span>
        <span className="font-mono text-xs text-amber-800">{relLabel(c.type)}</span>
        <span className={c.direction === "out" ? "font-semibold" : ""}>
          {c.direction === "out" ? <Link href={entityHref(workspace, c.other.id)} className="hover:underline">{object}</Link> : object}
        </span>
        <span className="ml-auto font-mono text-xs text-stone-400">{fmtDate(c.event_time)}</span>
      </div>
      {c.sources.map((s) => (
        <div key={s.id} className="mt-2 border-l-2 border-stone-200 pl-3 text-sm">
          {s.quote && <p className="text-stone-600">“{s.quote}”</p>}
          <p className="font-mono text-xs text-stone-500">
            {s.url ? <a href={s.url} target="_blank" rel="noreferrer" className="hover:underline">{s.source || s.title}</a> : s.source || s.title}
            {s.published_at && ` · ${fmtDate(s.published_at)}`}
          </p>
        </div>
      ))}
    </li>
  );
}

function EntityPage() {
  const { id: workspace } = useParams<{ id: string }>();
  const params = useSearchParams();
  const router = useRouter();
  const entityId = params.get("id") ?? "";
  const [since, setSince] = useState(params.get("since") ?? "");
  const [brief, setBrief] = useState<EntityBrief | null>(null);
  const [ws, setWs] = useState<WorkspaceInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  useEffect(() => {
    api.workspace(workspace).then(setWs, () => null);
  }, [workspace]);

  useEffect(() => {
    if (!entityId) return;
    setError(null);
    api.entity(workspace, entityId, since || undefined).then(setBrief, (e) => setError(e.message));
  }, [workspace, entityId, since]);

  const types = useMemo(() => {
    const count = new Map<string, number>();
    brief?.connections.forEach((c) => count.set(c.type, (count.get(c.type) ?? 0) + 1));
    return [...count.entries()].sort((a, b) => b[1] - a[1]);
  }, [brief]);

  const e = brief?.entity;
  const shown = brief?.connections.filter((c) => !filter || c.type === filter) ?? [];
  return (
    <>
      <Header workspace={workspace} name={ws?.name} />
      <main className="mx-auto max-w-6xl px-6 py-8">
        {error && <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        {!brief && !error && <p className="font-mono text-sm text-stone-500">Reading the graph…</p>}
        {brief && e && (
          <>
            <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone-300 pb-5">
              <div>
                <p className="font-mono text-xs uppercase tracking-wide text-stone-500">{e.type}</p>
                <h1 className="font-serif text-4xl font-bold text-stone-900">{e.name}</h1>
                {e.aliases.length > 0 && <p className="mt-1 text-sm text-stone-500">also: {e.aliases.join(", ")}</p>}
                <p className="mt-2 font-mono text-xs text-stone-500">
                  {brief.timeline.length} articles · first seen {fmtDate(brief.first_seen)} · last seen {fmtDate(brief.last_seen)} ·{" "}
                  {brief.connections.length} facts
                </p>
              </div>
              <div className="flex gap-2">
                <Link
                  href={`/w/${workspace}?q=${encodeURIComponent(`What is the latest on ${e.name}?`)}`}
                  className="rounded-lg bg-stone-900 px-4 py-2 text-sm font-semibold text-white hover:bg-stone-700"
                >
                  Ask about {e.name.length > 24 ? "this" : e.name}
                </Link>
                <Link href={`/w/${workspace}/connect?src=${encodeURIComponent(e.id)}`} className="rounded-lg border border-stone-300 px-4 py-2 text-sm text-stone-700 hover:border-stone-500">
                  Connect to…
                </Link>
              </div>
            </div>

            <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_320px]">
              <div className="min-w-0 space-y-8">
                <section className="rounded-xl border border-amber-300 bg-amber-50/60 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="font-serif text-xl font-semibold text-stone-900">What changed since</p>
                    <input
                      type="date"
                      value={since}
                      onChange={(ev) => {
                        setSince(ev.target.value);
                        router.replace(`${entityHref(workspace, entityId)}${ev.target.value ? `&since=${ev.target.value}` : ""}`);
                      }}
                      className="rounded-md border border-amber-300 bg-white px-2 py-1 font-mono text-sm outline-none"
                    />
                  </div>
                  {!since && <p className="mt-2 text-sm text-stone-600">Pick a date to see the facts about {e.name} reported after it.</p>}
                  {since && (
                    <>
                      <p className="mt-1 text-sm text-stone-600">
                        {brief.changes.length} new {brief.changes.length === 1 ? "fact" : "facts"} reported on or after {fmtDate(since)}.
                      </p>
                      <ul className="mt-3 space-y-3">
                        {brief.changes.slice(0, 12).map((c) => (
                          <Fact key={c.id} c={c} workspace={workspace} self={e.name} />
                        ))}
                      </ul>
                    </>
                  )}
                </section>

                <section>
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="mr-2 font-serif text-xl font-semibold text-stone-900">Connections</p>
                    <button onClick={() => setFilter("")} className={`rounded-full px-2.5 py-0.5 font-mono text-xs ${!filter ? "bg-stone-900 text-white" : "bg-stone-200 text-stone-700"}`}>
                      all
                    </button>
                    {types.slice(0, 8).map(([t, n]) => (
                      <button key={t} onClick={() => setFilter(t)} className={`rounded-full px-2.5 py-0.5 font-mono text-xs ${filter === t ? "bg-stone-900 text-white" : "bg-stone-200 text-stone-700"}`}>
                        {relLabel(t)} {n}
                      </button>
                    ))}
                  </div>
                  <ul className="mt-4 space-y-3">
                    {shown.map((c) => (
                      <Fact key={c.id} c={c} workspace={workspace} self={e.name} />
                    ))}
                    {!shown.length && <li className="text-sm text-stone-500">No facts about {e.name} yet.</li>}
                  </ul>
                </section>
              </div>

              <aside className="space-y-4">
                <EntityPicker workspace={workspace} placeholder="Open another entity…" onPick={(x) => router.push(entityHref(workspace, x.id))} />
                <div className="rounded-lg border border-stone-200 bg-white p-4">
                  <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Coverage timeline</p>
                  <ol className="mt-3 space-y-3 border-l border-stone-200 pl-4">
                    {brief.timeline.map((a, i) => (
                      <li key={`${a.url}-${i}`} className="text-sm">
                        <span className="font-mono text-xs text-stone-500">
                          {fmtDate(a.published_at)} · {a.source}
                        </span>
                        <br />
                        {a.url ? (
                          <a href={a.url} target="_blank" rel="noreferrer" className="text-stone-800 hover:underline">{a.title}</a>
                        ) : (
                          <span className="text-stone-800">{a.title}</span>
                        )}
                      </li>
                    ))}
                    {!brief.timeline.length && <li className="text-sm text-stone-500">No articles found.</li>}
                  </ol>
                </div>
              </aside>
            </div>
          </>
        )}
      </main>
    </>
  );
}

export default function Page() {
  return (
    <Suspense>
      <EntityPage />
    </Suspense>
  );
}
