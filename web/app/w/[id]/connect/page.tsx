"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { EntityPicker } from "@/components/EntityPicker";
import { Header } from "@/components/Header";
import { api, entityHref, fmtDate, relLabel, type EntityRef, type PathResult, type WorkspaceInfo } from "@/lib/api";

function Connect() {
  const { id: workspace } = useParams<{ id: string }>();
  const params = useSearchParams();
  const router = useRouter();
  const [ws, setWs] = useState<WorkspaceInfo | null>(null);
  const [src, setSrc] = useState<EntityRef | null>(null);
  const [dst, setDst] = useState<EntityRef | null>(null);
  const [path, setPath] = useState<PathResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    api.workspace(workspace).then(setWs, () => null);
  }, [workspace]);

  // Entities named in the URL: load their names so the pickers show them.
  useEffect(() => {
    const s = params.get("src"), d = params.get("dst");
    if (s) api.entity(workspace, s).then((b) => setSrc(b.entity), () => null);
    if (d) api.entity(workspace, d).then((b) => setDst(b.entity), () => null);
  }, [params, workspace]);

  useEffect(() => {
    if (!src || !dst) return;
    setLoading(true);
    setError(null);
    router.replace(`/w/${workspace}/connect?src=${encodeURIComponent(src.id)}&dst=${encodeURIComponent(dst.id)}`);
    api
      .connect(workspace, src.id, dst.id)
      .then(setPath, (e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [src, dst, workspace, router]);

  return (
    <>
      <Header workspace={workspace} name={ws?.name} />
      <main className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="font-serif text-3xl font-bold text-stone-900">How are they connected?</h1>
        <p className="mt-2 text-stone-600">Pick two entities. Wirepath finds the shortest chain of reported facts between them, with the article behind each step.</p>
        <div className="mt-6 grid gap-3 md:grid-cols-[1fr_auto_1fr] md:items-center">
          <EntityPicker workspace={workspace} value={src} onPick={setSrc} placeholder="From…" />
          <span className="text-center font-mono text-stone-400">↔</span>
          <EntityPicker workspace={workspace} value={dst} onPick={setDst} placeholder="To…" />
        </div>

        {loading && <p className="mt-8 font-mono text-sm text-stone-500">Searching the graph…</p>}
        {error && <p className="mt-8 rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        {path && !loading && (
          <div className="mt-10">
            {!path.found ? (
              <p className="rounded-lg border border-stone-200 bg-white p-6 text-stone-700">
                No chain of four facts or fewer joins {path.start.name} and {path.end.name} in this desk.
              </p>
            ) : (
              <ol className="relative space-y-0">
                <Node e={path.start} workspace={workspace} />
                {path.steps.map((s, i) => {
                  const article = s.entity.type === "Article";
                  return (
                    <li key={i}>
                      <div className="ml-5 border-l-2 border-dashed border-amber-400 py-3 pl-6">
                        <p className="font-mono text-xs text-amber-800">
                          {article ? (s.relation === "MENTIONS" ? "is reported in" : relLabel(s.relation)) : relLabel(s.relation)}
                          {s.event_time && <span className="text-stone-400"> · {fmtDate(s.event_time)}</span>}
                        </p>
                        {s.sources.map((src) => (
                          <p key={src.id} className="mt-1 text-sm text-stone-600">
                            {src.quote ? `“${src.quote}” ` : ""}
                            <span className="font-mono text-xs text-stone-500">
                              {src.url ? <a href={src.url} target="_blank" rel="noreferrer" className="hover:underline">{src.source || src.title}</a> : src.source}
                            </span>
                          </p>
                        ))}
                      </div>
                      <Node e={s.entity} workspace={workspace} />
                    </li>
                  );
                })}
              </ol>
            )}
          </div>
        )}
      </main>
    </>
  );
}

function Node({ e, workspace }: { e: EntityRef; workspace: string }) {
  const article = e.type === "Article";
  return (
    <div className="flex items-center gap-3">
      <span className={`h-3 w-3 shrink-0 rounded-full ${article ? "bg-amber-600" : "bg-stone-900"} ml-[14px]`} />
      {article ? (
        <span className="font-serif text-base text-stone-700">{e.name}</span>
      ) : (
        <Link href={entityHref(workspace, e.id)} className="font-serif text-lg font-semibold text-stone-900 hover:underline">
          {e.name} <span className="font-mono text-xs font-normal text-stone-400">{e.type}</span>
        </Link>
      )}
    </div>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Connect />
    </Suspense>
  );
}
