export type ArticleCard = {
  id: string;
  url: string;
  title: string;
  source: string;
  published_at: string;
};

export type Citation =
  | { n: number; kind: "passage"; article: ArticleCard; text: string }
  | { n: number; kind: "fact"; text: string };

export type GraphNode = { id: string; label: string; type: string };
export type GraphEdge = { id: string; source: string; target: string; label: string; event_time: string | null };

export type AskResponse = {
  answer: string;
  explanation: string;
  citations: Citation[];
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  as_of?: string | null;
  timings: { retrieval_s?: number; llm_s?: number; total_s?: number };
  cost_usd: number;
};

export type Timeline = {
  entity: { id: string; name: string; type: string };
  articles: { title: string; source: string; published_at: string; url: string }[];
};

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new Error((await res.text()) || res.statusText);
  return res.json() as Promise<T>;
}

export async function ask(question: string, asOf?: string): Promise<AskResponse> {
  const res = await fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question, as_of: asOf || null }),
  });
  return json<AskResponse>(res);
}

export async function timeline(entityId: string): Promise<Timeline> {
  return json<Timeline>(await fetch(`/api/timeline?entity_id=${encodeURIComponent(entityId)}`));
}
