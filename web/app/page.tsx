"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Header } from "@/components/Header";
import { api, DEMO } from "@/lib/api";

const EXAMPLES = [
  "What happened between OpenAI's board and Sam Altman in November 2023?",
  "How is Sam Bankman-Fried connected to Alameda Research?",
  "Did TechCrunch and The Verge both report on Google's antitrust trial?",
];

const FEATURES = [
  {
    title: "Answers that show their path",
    body: "Every claim cites the article it came from, and the graph shows the facts that join them: who did what, where, and when.",
  },
  {
    title: "Ask as of any date",
    body: "Every fact keeps the time it was reported. Ask what was known on Oct 15 and get the answer you would have got that day.",
  },
  {
    title: "What changed since",
    body: "Open any person or company: its connections, the articles that mention it, and what is new since the date you pick.",
  },
  {
    title: "Your feeds, your graph",
    body: "Paste links, an RSS feed, or text. Wirepath reads it, pulls out entities and facts, and adds them to your desk's graph.",
  },
];

export default function Home() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ws = await api.createWorkspace(name.trim() || "My news desk");
      router.push(`/w/${ws.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <>
      <Header />
      <main className="mx-auto max-w-6xl px-6 py-14">
        <section className="grid gap-10 lg:grid-cols-5">
          <div className="lg:col-span-3">
            <h1 className="font-serif text-5xl font-bold leading-tight tracking-tight text-stone-900">
              Follow the wire.
              <br />
              See the path.
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-stone-600">
              Wirepath turns the news you follow into a knowledge graph. Ask a question and get an answer that cites its
              articles and shows the chain of facts that connects them, as it stood on any date.
            </p>
            <div className="mt-8 space-y-2">
              <p className="font-mono text-xs uppercase tracking-wide text-stone-500">Try the demo desk · 609 articles, Sep to Dec 2023</p>
              {EXAMPLES.map((q) => (
                <Link
                  key={q}
                  href={`/w/${DEMO}?q=${encodeURIComponent(q)}`}
                  className="block rounded-lg border border-stone-300 bg-white px-4 py-3 text-stone-800 hover:border-amber-500"
                >
                  {q} <span className="text-amber-700">→</span>
                </Link>
              ))}
            </div>
          </div>
          <div className="lg:col-span-2">
            <form onSubmit={start} className="rounded-xl border border-stone-300 bg-white p-6 shadow-sm">
              <p className="font-serif text-2xl font-semibold">Start your own desk</p>
              <p className="mt-2 text-sm text-stone-600">
                A desk is your own graph. Feed it the links and feeds you track, then ask across all of them. No sign-up:
                the desk&rsquo;s link is its key, so keep it.
              </p>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Fintech regulation, Client: Acme"
                className="mt-4 w-full rounded-lg border border-stone-300 px-4 py-3 outline-none focus:border-amber-500"
              />
              <button disabled={busy} className="mt-3 w-full rounded-lg bg-stone-900 py-3 font-semibold text-white hover:bg-stone-700 disabled:opacity-50">
                {busy ? "Creating…" : "Create desk"}
              </button>
              {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
            </form>
          </div>
        </section>

        <section className="mt-16 grid gap-6 border-t border-stone-300 pt-10 md:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((f) => (
            <div key={f.title}>
              <p className="font-serif text-lg font-semibold text-stone-900">{f.title}</p>
              <p className="mt-2 text-sm leading-relaxed text-stone-600">{f.body}</p>
            </div>
          ))}
        </section>

        <section className="mt-12 rounded-xl bg-stone-900 p-8 text-stone-100">
          <p className="font-mono text-xs uppercase tracking-wide text-amber-400">Measured, not claimed</p>
          <p className="mt-2 max-w-3xl font-serif text-2xl">
            The same text and the same model, answered two ways: top-k vector search, and Wirepath&rsquo;s graph. Same 2,300
            questions, accuracy, cost and latency, rerun with one command.
          </p>
          <Link href="/benchmark" className="mt-4 inline-block font-mono text-sm text-amber-400 hover:underline">
            see the benchmark →
          </Link>
        </section>
      </main>
      <footer className="mx-auto max-w-6xl px-6 pb-10 font-mono text-xs text-stone-400">
        Built on HydraDB and SelfGraph · open source (MIT)
      </footer>
    </>
  );
}
