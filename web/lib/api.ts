export const DEMO = "news-2023";

export type ArticleCard = {
  id: string;
  url: string | null;
  title: string;
  source: string;
  published_at: string | null;
};

export type Citation =
  | { n: number; kind: "passage"; article: ArticleCard; text: string }
  | { n: number; kind: "fact"; text: string };

export type GraphNode = { id: string; label: string; type: string };
export type GraphEdge = { id: string; source: string; target: string; label: string; event_time: string | null };

export type AskResponse = {
  id: string;
  workspace: string;
  workspace_name?: string;
  question: string;
  answer: string;
  explanation: string;
  citations: Citation[];
  graph: { nodes: GraphNode[]; edges: GraphEdge[] };
  as_of?: string | null;
  timings: { retrieval_s?: number; llm_s?: number; total_s?: number };
  cost_usd: number;
  offline?: boolean;
  created_at?: string;
};

export type ArticleRow = {
  id: string;
  title: string;
  source: string;
  published_at: string;
  status: "queued" | "processing" | "done" | "failed";
  error?: string | null;
  entities?: number | null;
  relations?: number | null;
};

export type WorkspaceInfo = {
  id: string;
  name: string;
  namespace: string;
  readonly: boolean;
  created_at: string;
  article_count: number;
  recent_articles: ArticleRow[];
  recent_answers: { id: string; question: string; as_of: string | null; created_at: string }[];
};

export type EntityRef = { id: string; name: string; type: string };
export type Source = ArticleCard & { quote: string | null };

export type Connection = {
  id: string;
  type: string;
  direction: "out" | "in";
  other: EntityRef;
  event_time: string | null;
  source_count: number;
  sources: Source[];
};

export type EntityBrief = {
  entity: EntityRef & { aliases: string[]; source_count: number };
  connections: Connection[];
  since: string | null;
  changes: Connection[];
  timeline: { title: string; source: string; published_at: string; url: string | null }[];
  first_seen: string | null;
  last_seen: string | null;
};

export type PathResult = {
  found: boolean;
  start: EntityRef;
  end: EntityRef;
  steps: { relation: string; direction: string; entity: EntityRef; event_time: string | null; sources: Source[] }[];
};

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let message = res.statusText;
    try {
      const body = await res.json();
      message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* not JSON */
    }
    throw new Error(message || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

const post = (url: string, body: unknown) =>
  fetch(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  ask: (workspace: string, question: string, asOf?: string) =>
    post("/api/ask", { workspace, question, as_of: asOf || null }).then(json<AskResponse>),
  answer: (id: string) => fetch(`/api/answers/${encodeURIComponent(id)}`).then(json<AskResponse>),
  workspace: (id: string) => fetch(`/api/workspaces/${encodeURIComponent(id)}`).then(json<WorkspaceInfo>),
  createWorkspace: (name: string) => post("/api/workspaces", { name }).then(json<WorkspaceInfo>),
  articles: (id: string) => fetch(`/api/workspaces/${encodeURIComponent(id)}/articles`).then(json<ArticleRow[]>),
  addSource: (id: string, body: { kind: "url" | "rss" | "text"; value: string; title?: string; source?: string; published_at?: string }) =>
    post(`/api/workspaces/${encodeURIComponent(id)}/sources`, body).then(
      json<{ added: ArticleCard[]; skipped: ArticleCard[]; errors: string[] }>,
    ),
  retry: (id: string, articleId: string) => post(`/api/workspaces/${encodeURIComponent(id)}/articles/retry`, { id: articleId }).then(json),
  search: (workspace: string, q: string) =>
    fetch(`/api/search?workspace=${encodeURIComponent(workspace)}&q=${encodeURIComponent(q)}`).then(json<EntityRef[]>),
  entity: (workspace: string, id: string, since?: string) =>
    fetch(
      `/api/entity?workspace=${encodeURIComponent(workspace)}&id=${encodeURIComponent(id)}${since ? `&since=${since}` : ""}`,
    ).then(json<EntityBrief>),
  connect: (workspace: string, src: string, dst: string) =>
    fetch(`/api/connect?workspace=${encodeURIComponent(workspace)}&src=${encodeURIComponent(src)}&dst=${encodeURIComponent(dst)}`).then(
      json<PathResult>,
    ),
};

export const entityHref = (workspace: string, id: string) => `/w/${workspace}/entity?id=${encodeURIComponent(id)}`;

export function fmtDate(iso: string | null | undefined) {
  if (!iso) return "undated";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** "TOLD_REPORTERS" -> "told reporters" */
export const relLabel = (type: string) => type.toLowerCase().replace(/_/g, " ");
