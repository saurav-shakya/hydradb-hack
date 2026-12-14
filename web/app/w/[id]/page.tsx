"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { AnswerView } from "@/components/AnswerView";
import { EntityPicker } from "@/components/EntityPicker";
import { Header } from "@/components/Header";
import { SourcesPanel } from "@/components/SourcesPanel";
import { api, entityHref, fmtDate, type AskResponse, type WorkspaceInfo } from "@/lib/api";

function Desk() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const params = useSearchParams();
  const [ws, setWs] = useState<WorkspaceInfo | null>(null);
  const [missing, setMissing] = useState(false);
  const [question, setQuestion] = useState(params.get("q") ?? "");
  const [asOf, setAsOf] = useState(params.get("as_of") ?? "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResponse | null>(null);
  const asked = useRef(false);

  const refresh = useCallback(() => {
    api.workspace(id).then(setWs, () => setMissing(true));
  }, [id]);
  useEffect(refresh, [refresh]);

  const run = useCallback(
    async (q: string, date: string) => {
      if (!q.trim()) return;
      setLoading(true);
      setError(null);
      try {
        const res = await api.ask(id, q.trim(), date);
        setResult(res);
        refresh();
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setLoading(false);
      }
    },
    [id, refresh],
  );

  useEffect(() => {
    const q = params.get("q");
    if (q && !asked.current) {
      asked.current = true;
      run(q, params.get("as_of") ?? "");
    }
  }, [params, run]);

  if (missing) {
    return (
      <main className="mx-auto max-w-xl px-6 py-24 text-center">
        <p className="font-serif text-3xl">No desk at this link.</p>
        <Link href="/" className="mt-4 inline-block text-amber-700 underline">Start a new one</Link>
      </main>
    );
  }

  const empty = ws && !ws.readonly && ws.article_count === 0;
  return (
    <>
      <Header workspace={id} name={ws?.name} />
      <main className="mx-auto max-w-6xl px-6 py-8">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="font-serif text-3xl font-bold text-stone-900">{ws?.name ?? " "}</h1>
            <p className="mt-1 font-mono text-xs text-stone-500">
              {ws ? `${ws.article_count} articles in the graph` : "loading…"}
              {ws && !ws.readonly && " · bookmark this page: its link is the only key to this desk"}
            </p>
          </div>
          <div className="w-full max-w-xs">
            <EntityPicker workspace={id} placeholder="Open a person or company…" onPick={(e) => router.push(entityHref(id, e.id))} />
          </div>
        </div>

        <div className="grid gap-8 lg:grid-cols-[1fr_320px]">
          <div className="min-w-0">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                run(question, asOf);
              }}
              className="flex flex-col gap-3 md:flex-row"
            >
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={empty ? "Add a source first, then ask about it" : "Ask about the people, companies and events in this desk…"}
                className="flex-1 rounded-lg border border-stone-300 bg-white px-4 py-3 text-stone-900 shadow-sm outline-none focus:border-amber-500"
              />
              <label className="flex items-center gap-2 rounded-lg border border-stone-300 bg-white px-3 text-sm text-stone-600" title="Answer from what was reported up to this date">
                as of
                <input type="date" value={asOf} onChange={(e) => setAsOf(e.target.value)} className="bg-transparent py-2 font-mono text-stone-900 outline-none" />
              </label>
              <button disabled={loading} className="rounded-lg bg-stone-900 px-6 py-3 font-semibold text-white hover:bg-stone-700 disabled:opacity-50">
                {loading ? "Tracing…" : "Ask"}
              </button>
            </form>

            {error && <p className="mt-6 rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}
            {loading && !result && <p className="mt-10 font-mono text-sm text-stone-500">Walking the graph…</p>}
            {result && (
              <div className={`mt-8 ${loading ? "opacity-50" : ""}`}>
                <AnswerView result={result} stacked />
              </div>
            )}
            {!result && !loading && ws && (
              <div className="mt-10 grid gap-6 md:grid-cols-2">
                <div>
                  <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Latest in this desk</p>
                  <ul className="mt-3 space-y-3">
                    {ws.recent_articles.filter((a) => a.status === "done").slice(0, 6).map((a) => (
                      <li key={a.id} className="text-sm">
                        <span className="font-mono text-xs text-stone-500">{a.source} · {fmtDate(a.published_at)}</span>
                        <p className="text-stone-800">{a.title}</p>
                      </li>
                    ))}
                    {empty && <li className="text-sm text-stone-500">Nothing yet. Add a link, a feed, or pasted text on the right.</li>}
                  </ul>
                </div>
                <div>
                  <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Asked here before</p>
                  <ul className="mt-3 space-y-2">
                    {ws.recent_answers.map((a) => (
                      <li key={a.id}>
                        <Link href={`/a/${a.id}`} className="text-sm text-stone-800 hover:text-amber-800 hover:underline">
                          {a.question}
                        </Link>
                      </li>
                    ))}
                    {!ws.recent_answers.length && <li className="text-sm text-stone-500">No questions yet.</li>}
                  </ul>
                </div>
              </div>
            )}
          </div>
          <aside>{ws && <SourcesPanel workspace={id} readonly={ws.readonly} onChange={refresh} />}</aside>
        </div>
      </main>
    </>
  );
}

export default function Page() {
  return (
    <Suspense>
      <Desk />
    </Suspense>
  );
}
