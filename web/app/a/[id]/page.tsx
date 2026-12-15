"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AnswerView } from "@/components/AnswerView";
import { Header } from "@/components/Header";
import { api, fmtDate, type AskResponse } from "@/lib/api";

export default function SharedAnswer() {
  const { id } = useParams<{ id: string }>();
  const [result, setResult] = useState<AskResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.answer(id).then(setResult, (e) => setError(e.message));
  }, [id]);

  return (
    <>
      <Header />
      <main className="mx-auto max-w-6xl px-6 py-10">
        {error && <p className="rounded-lg bg-red-50 p-4 text-sm text-red-800">{error}</p>}
        {result && (
          <>
            <p className="font-mono text-xs uppercase tracking-wide text-stone-500">
              Asked in {result.workspace_name} · {fmtDate(result.created_at)}
            </p>
            <h1 className="mt-1 mb-8 font-serif text-2xl text-stone-800">“{result.question}”</h1>
            <AnswerView result={result} />
            <div className="mt-12 flex flex-wrap items-center gap-4 rounded-xl bg-stone-900 p-6 text-stone-100">
              <p className="font-serif text-xl">Answers like this, from the news you track.</p>
              <Link href="/" className="ml-auto rounded-lg bg-amber-500 px-5 py-2 font-semibold text-stone-950 hover:bg-amber-400">
                Start your desk
              </Link>
              <Link href={`/w/${result.workspace}?q=${encodeURIComponent(result.question)}`} className="font-mono text-sm text-amber-400 hover:underline">
                ask a follow-up →
              </Link>
            </div>
          </>
        )}
      </main>
    </>
  );
}
