"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { GraphView } from "@/components/GraphView";
import { entityHref, fmtDate, type AskResponse, type Citation } from "@/lib/api";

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
          {c.article.url ? (
            <a
              href={c.article.url}
              target="_blank"
              rel="noreferrer"
              className="font-serif text-base font-semibold text-stone-900 hover:underline"
            >
              {c.article.title}
            </a>
          ) : (
            <p className="font-serif text-base font-semibold text-stone-900">{c.article.title}</p>
          )}
          <p className="mt-2 line-clamp-4 text-sm leading-relaxed text-stone-600">{c.text}</p>
        </>
      ) : (
        <p className="font-mono text-sm text-stone-800">{c.text}</p>
      )}
    </li>
  );
}

export function ShareButton({ id }: { id: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={async () => {
        await navigator.clipboard.writeText(`${location.origin}/a/${id}`);
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      }}
      className="rounded-md border border-stone-300 px-3 py-1 font-mono text-xs text-stone-600 hover:border-stone-500 hover:text-stone-900"
    >
      {copied ? "link copied" : "share answer"}
    </button>
  );
}

export function AnswerView({
  result,
  showShare = true,
  stacked = false,
}: {
  result: AskResponse;
  showShare?: boolean;
  stacked?: boolean;
}) {
  const router = useRouter();
  const [active, setActive] = useState<number | null>(null);
  const cited = new Set(
    [...result.explanation.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)].flatMap((m) => m[1].split(",").map((s) => Number(s.trim()))),
  );
  const shown = cited.size ? result.citations.filter((c) => cited.has(c.n)) : result.citations.slice(0, 8);
  const rest = result.citations.length - shown.length;
  const [showAll, setShowAll] = useState(false);

  function cite(n: number) {
    setActive(n);
    if (!cited.has(n)) setShowAll(true);
    requestAnimationFrame(() => document.getElementById(`cite-${n}`)?.scrollIntoView({ behavior: "smooth", block: "center" }));
  }

  return (
    <section className={stacked ? "flex flex-col gap-6" : "grid gap-6 lg:grid-cols-5"}>
      <div className={stacked ? "contents" : "lg:col-span-3"}>
        <div className={stacked ? "order-1" : ""}>
          <div className="flex items-center justify-between gap-3">
            <p className="font-mono text-xs uppercase tracking-wide text-stone-500">
              Answer{result.as_of ? ` · as known on ${fmtDate(result.as_of)}` : ""}
              {result.offline && <span className="ml-2 rounded bg-stone-200 px-1.5 py-0.5 normal-case">offline mode</span>}
            </p>
            {showShare && <ShareButton id={result.id} />}
          </div>
          <p className="mt-1 font-serif text-3xl font-bold text-stone-900">{result.answer}</p>
          <p className="mt-4 whitespace-pre-line leading-relaxed text-stone-700">
            <WithCitations text={result.explanation} onCite={cite} />
          </p>
          <p className="mt-4 font-mono text-xs text-stone-400">
            graph {result.timings.retrieval_s?.toFixed(2) ?? "–"}s · model {result.timings.llm_s?.toFixed(2) ?? "–"}s · $
            {result.cost_usd.toFixed(4)}
          </p>
        </div>
        <div className={stacked ? "order-3" : ""}>
          <h2 className="mt-8 mb-3 font-mono text-xs uppercase tracking-wide text-stone-500">
            {cited.size ? "Cited sources and facts" : "Sources and facts"}
          </h2>
          <ul className="space-y-3">
            {(showAll ? result.citations : shown).map((c) => (
              <SourceCard key={c.n} c={c} active={active === c.n} />
            ))}
          </ul>
          {rest > 0 && (
            <button onClick={() => setShowAll((s) => !s)} className="mt-3 font-mono text-xs text-stone-500 hover:text-stone-900">
              {showAll ? "show cited only" : `show ${rest} more context items the model read`}
            </button>
          )}
        </div>
      </div>
      <aside className={stacked ? "order-2" : "lg:col-span-2"}>
        <div className={`${stacked ? "" : "sticky top-6"} rounded-lg border border-stone-200 bg-white p-3`}>
          <p className="mb-1 font-mono text-xs uppercase tracking-wide text-stone-500">The path · click an entity to open it</p>
          <GraphView
            nodes={result.graph.nodes}
            edges={result.graph.edges}
            onSelect={(n) => n.type !== "Article" && router.push(entityHref(result.workspace, n.id))}
          />
        </div>
      </aside>
    </section>
  );
}
