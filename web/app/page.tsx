"use client";

import Link from "next/link";
import { useState } from "react";
import { GraphView } from "@/components/GraphView";
import { ask, timeline, type AskResponse, type Citation, type GraphNode, type Timeline } from "@/lib/api";

const EXAMPLES = [
  "How is Sam Bankman-Fried connected to Alameda Research?",
  "What happened between OpenAI's board and Sam Altman in November 2023?",
  "Which companies did the EU press under the Digital Services Act?",
  "What did The Verge report about Google's antitrust trial?",
];

function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** Turn "... [2] ... [3, 4]" into text with clickable citation chips. */
function WithCitations({ text, onCite }: { text: string; onCite: (n: number) => void }) {
  const parts = text.split(/(\[\d+(?:\s*,\s*\d+)*\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = p.match(/^\[(.+)\]$/);
        if (!m) return <span key={i}>{p}</span>;
        return m[1].split(",").map((s) => {
          const n = Number(s.trim());
          return (
            <button
              key={`${i}-${n}`}
              onClick={() => onCite(n)}
              className="mx-0.5 rounded bg-amber-100 px-1.5 py-0.5 align-baseline font-mono text-xs text-amber-900 hover:bg-amber-200"
            >
              {n}
            </button>
          );
        });
      })}
    </>
  );
}

function SourceCard({ c, active }: { c: Citation; active: boolean }) {
  return (
    <li
      id={`cite-${c.n}`}
      className={`rounded-lg border p-4 transition ${active ? "border-amber-500 bg-amber-50" : "border-stone-200 bg-white"}`}
    >
      <div className="mb-1 flex items-center gap-2 font-mono text-xs text-stone-500">
        <span className="rounded bg-stone-100 px-1.5 py-0.5 text-stone-700">{c.n}</span>
        {c.kind === "passage" ? (
          <>
            <span className="font-semibold text-stone-800">{c.article.source}</span>
            <span>·</span>
            <span>{fmtDate(c.article.published_at)}</span>
          </>
        ) : (
          <span className="font-semibold text-emerald-800">graph fact</span>
        )}
      </div>
      {c.kind === "passage" ? (
        <>
          <a href={c.article.url} target="_blank" rel="noreferrer" className="font-serif text-base font-semibold text-stone-900 hover:underline">
            {c.article.title}
          </a>
          <p className="mt-2 line-clamp-4 text-sm leading-relaxed text-stone-600">{c.text}</p>
        </>
      ) : (
        <p className="font-mono text-sm text-stone-800">{c.text}</p>
      )}
    </li>
  );
}

export default function Home() {
  const [question, setQuestion] = useState("");
  const [asOf, setAsOf] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AskResponse | null>(null);
  const [active, setActive] = useState<number | null>(null);
  const [tl, setTl] = useState<Timeline | null>(null);

  async function run(q: string) {
    if (!q.trim()) return;
    setQuestion(q);
    setLoading(true);
    setError(null);
    setTl(null);
    try {
      setResult(await ask(q, asOf));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  function cite(n: number) {
    setActive(n);
    document.getElementById(`cite-${n}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  async function openEntity(node: GraphNode) {
    if (node.type === "Article") return;
    try {
      setTl(await timeline(node.id));
    } catch {
      setTl(null);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <header className="mb-8 flex items-end justify-between border-b border-stone-300 pb-4">
        <div>
          <h1 className="font-serif text-4xl font-bold tracking-tight text-stone-900">Wirepath</h1>
          <p className="mt-1 text-stone-600">Follow the wire. See the path. Every answer shows its sources and the facts that connect them.</p>
        </div>
        <Link href="/benchmark" className="font-mono text-xs text-stone-500 hover:text-stone-900">benchmark →</Link>
      </header>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(question);
        }}
        className="flex flex-col gap-3 md:flex-row"
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about people, companies, and events in the news…"
          className="flex-1 rounded-lg border border-stone-300 bg-white px-4 py-3 text-stone-900 shadow-sm outline-none focus:border-amber-500"
        />
        <label className="flex items-center gap-2 rounded-lg border border-stone-300 bg-white px-3 text-sm text-stone-600">
          as of
          <input
            type="date"
            min="2023-09-01"
            max="2023-12-31"
            value={asOf}
            onChange={(e) => setAsOf(e.target.value)}
            className="bg-transparent py-2 font-mono text-stone-900 outline-none"
          />
        </label>
        <button
          disabled={loading}
          className="rounded-lg bg-stone-900 px-6 py-3 font-semibold text-white hover:bg-stone-700 disabled:opacity-50"
        >
          {loading ? "Tracing…" : "Ask"}
        </button>
      </form>

      <div className="mt-3 flex flex-wrap gap-2">
        {EXAMPLES.map((ex) => (
          <button key={ex} onClick={() => run(ex)} className="rounded-full border border-stone-300 px-3 py-1 text-xs text-stone-600 hover:border-stone-500">
            {ex}
          </button>
        ))}
      </div>

      {error && <p className="mt-6 rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}

      {result && (
        <section className="mt-8 grid gap-6 lg:grid-cols-5">
          <div className="lg:col-span-3">
            <p className="font-mono text-xs uppercase tracking-wide text-stone-500">
              Answer{result.as_of ? ` · as of ${fmtDate(result.as_of)}` : ""}
            </p>
            <p className="mt-1 font-serif text-3xl font-bold text-stone-900">{result.answer}</p>
            <p className="mt-4 whitespace-pre-line leading-relaxed text-stone-700">
              <WithCitations text={result.explanation} onCite={cite} />
            </p>
            <p className="mt-4 font-mono text-xs text-stone-400">
              retrieval {result.timings.retrieval_s?.toFixed(2)}s · model {result.timings.llm_s?.toFixed(2)}s · ${result.cost_usd.toFixed(4)}
            </p>
            <h2 className="mt-8 mb-3 font-mono text-xs uppercase tracking-wide text-stone-500">Sources and facts</h2>
            <ul className="space-y-3">
              {result.citations.map((c) => (
                <SourceCard key={c.n} c={c} active={active === c.n} />
              ))}
            </ul>
          </div>
          <aside className="lg:col-span-2">
            <div className="sticky top-6 space-y-4">
              <div className="rounded-lg border border-stone-200 bg-white p-3">
                <p className="mb-1 font-mono text-xs uppercase tracking-wide text-stone-500">The path · click an entity for its timeline</p>
                <GraphView nodes={result.graph.nodes} edges={result.graph.edges} onSelect={openEntity} />
              </div>
              {tl && (
                <div className="rounded-lg border border-stone-200 bg-white p-4">
                  <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Timeline</p>
                  <p className="font-serif text-lg font-semibold">{tl.entity.name}</p>
                  <ol className="mt-3 space-y-2 border-l border-stone-200 pl-4">
                    {tl.articles.map((a) => (
                      <li key={a.url} className="text-sm">
                        <span className="font-mono text-xs text-stone-500">{fmtDate(a.published_at)} · {a.source}</span>
                        <br />
                        <a href={a.url} target="_blank" rel="noreferrer" className="text-stone-800 hover:underline">
                          {a.title}
                        </a>
                      </li>
                    ))}
                    {!tl.articles.length && <li className="text-sm text-stone-500">No articles found.</li>}
                  </ol>
                </div>
              )}
            </div>
          </aside>
        </section>
      )}
    </main>
  );
}
