import { promises as fs } from "fs";
import Link from "next/link";
import path from "path";

type Block = {
  n: number;
  strict: number;
  strict_ci95: [number, number];
  official: number;
  evidence_recall: number | null;
  cost_usd_per_q: number;
  latency_s_p50: number;
  latency_s_p95: number;
};
type Table = {
  split: string;
  model: string;
  systems: Record<string, { overall: Block; by_type: Record<string, Block>; p_vs_rag: number | null }>;
};

const TYPES = ["inference_query", "comparison_query", "temporal_query", "null_query"];
const pct = (x: number | null | undefined) => (x == null ? "–" : (100 * x).toFixed(1));

async function load(): Promise<Table | null> {
  try {
    return JSON.parse(await fs.readFile(path.join(process.cwd(), "public", "benchmark.json"), "utf8"));
  } catch {
    return null;
  }
}

export default async function Benchmark() {
  const t = await load();
  return (
    <main className="mx-auto max-w-5xl px-6 py-10">
      <Link href="/" className="font-mono text-xs text-stone-500 hover:text-stone-900">← Wirepath</Link>
      <h1 className="mt-2 font-serif text-3xl font-bold">Benchmark: MultiHop-RAG</h1>
      <p className="mt-2 max-w-3xl text-stone-600">
        609 real news articles, questions that need 2 to 4 of them, gold answers. Same text, same chunks, same model, same
        answer prompt for every system; only retrieval differs. Strict = normalized exact match. Official = the dataset&apos;s
        own scorer (one shared word counts). Rerun every number with <code className="font-mono">make eval</code>.
      </p>
      {!t ? (
        <p className="mt-8 rounded-lg border border-dashed border-stone-300 p-6 text-stone-500">
          Results are published after the frozen test run.
        </p>
      ) : (
        <>
          <table className="mt-8 w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-stone-300 text-left font-mono text-xs uppercase text-stone-500">
                <th className="py-2">System</th><th>Strict</th><th>Official</th><th>Evidence recall</th><th>$ / question</th><th>p50</th><th>p95</th><th>p vs RAG</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(t.systems).map(([name, s]) => (
                <tr key={name} className="border-b border-stone-200">
                  <td className="py-2 font-semibold">{name}</td>
                  <td>{pct(s.overall.strict)} <span className="text-xs text-stone-400">[{pct(s.overall.strict_ci95[0])}, {pct(s.overall.strict_ci95[1])}]</span></td>
                  <td>{pct(s.overall.official)}</td>
                  <td>{pct(s.overall.evidence_recall)}</td>
                  <td>${s.overall.cost_usd_per_q.toFixed(4)}</td>
                  <td>{s.overall.latency_s_p50.toFixed(2)}s</td>
                  <td>{s.overall.latency_s_p95.toFixed(2)}s</td>
                  <td>{s.p_vs_rag == null ? "–" : s.p_vs_rag.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h2 className="mt-10 font-mono text-xs uppercase text-stone-500">By question type (strict)</h2>
          <table className="mt-2 w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-stone-300 text-left font-mono text-xs text-stone-500">
                <th className="py-2">System</th>{TYPES.map((x) => <th key={x}>{x.replace("_query", "")}</th>)}
              </tr>
            </thead>
            <tbody>
              {Object.entries(t.systems).map(([name, s]) => (
                <tr key={name} className="border-b border-stone-200">
                  <td className="py-2 font-semibold">{name}</td>
                  {TYPES.map((x) => <td key={x}>{pct(s.by_type[x]?.strict)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4 font-mono text-xs text-stone-400">split: {t.split} · model: {t.model}</p>
        </>
      )}
    </main>
  );
}
