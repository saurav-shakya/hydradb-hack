"use client";

import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type SimulationNodeDatum } from "d3-force";
import { useEffect, useMemo, useState } from "react";
import type { GraphEdge, GraphNode } from "@/lib/api";

type SimNode = GraphNode & SimulationNodeDatum;
type SimLink = { source: SimNode; target: SimNode; label: string; id: string };

const W = 560;
const H = 360;

const COLORS: Record<string, string> = {
  Article: "#b45309",
  Person: "#1d4ed8",
  Organization: "#047857",
  Company: "#047857",
  NewsSource: "#7c2d12",
};

export function GraphView({
  nodes,
  edges,
  onSelect,
}: {
  nodes: GraphNode[];
  edges: GraphEdge[];
  onSelect?: (node: GraphNode) => void;
}) {
  const [frame, setFrame] = useState(0);
  const sim = useMemo(() => {
    const simNodes: SimNode[] = nodes.map((n) => ({ ...n }));
    const byId = new Map(simNodes.map((n) => [n.id, n]));
    const links: SimLink[] = edges
      .filter((e) => byId.has(e.source) && byId.has(e.target))
      .map((e) => ({ id: e.id, label: e.label, source: byId.get(e.source)!, target: byId.get(e.target)! }));
    const s = forceSimulation(simNodes)
      .force("link", forceLink<SimNode, SimLink>(links).distance(110))
      .force("charge", forceManyBody().strength(-260))
      .force("collide", forceCollide(34))
      .force("center", forceCenter(W / 2, H / 2))
      .stop();
    for (let i = 0; i < 300; i++) s.tick();
    // Fit the finished layout into the box instead of clamping nodes to its edges.
    const xs = simNodes.map((n) => n.x ?? 0), ys = simNodes.map((n) => n.y ?? 0);
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const pad = 40;
    const scale = Math.min((W - 2 * pad) / Math.max(x1 - x0, 1), (H - 2 * pad) / Math.max(y1 - y0, 1), 1.5);
    for (const n of simNodes) {
      n.x = pad + ((n.x ?? 0) - x0) * scale + (W - 2 * pad - (x1 - x0) * scale) / 2;
      n.y = pad + ((n.y ?? 0) - y0) * scale + (H - 2 * pad - (y1 - y0) * scale) / 2;
    }
    return { simNodes, links };
  }, [nodes, edges]);

  useEffect(() => setFrame((f) => f + 1), [sim]);

  if (!nodes.length) {
    return <div className="grid h-[360px] place-items-center text-sm text-stone-500">No graph facts cited for this answer.</div>;
  }
  const clamp = (v: number | undefined, max: number) => v ?? max / 2;

  return (
    <svg key={frame} viewBox={`0 0 ${W} ${H}`} className="h-[360px] w-full" role="img" aria-label="Graph of the cited facts">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" fill="#a8a29e" />
        </marker>
      </defs>
      {sim.links.map((l) => {
        const x1 = clamp(l.source.x, W), y1 = clamp(l.source.y, H), x2 = clamp(l.target.x, W), y2 = clamp(l.target.y, H);
        return (
          <g key={l.id}>
            {l.label === "MENTIONS" ? (
              <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#e7e5e4" strokeWidth={1} strokeDasharray="3 3" />
            ) : (
              <>
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#a8a29e" strokeWidth={1.75} markerEnd="url(#arrow)" />
                <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 4} textAnchor="middle" className="fill-amber-800 font-mono text-[9px]">
                  {l.label.toLowerCase().replace(/_/g, " ")}
                </text>
              </>
            )}
          </g>
        );
      })}
      {sim.simNodes.map((n) => {
        const x = clamp(n.x, W), y = clamp(n.y, H);
        const color = COLORS[n.type] ?? "#57534e";
        return (
          <g key={n.id} transform={`translate(${x},${y})`} className="cursor-pointer" onClick={() => onSelect?.(n)}>
            <circle r={n.type === "Article" ? 7 : 10} fill={color} fillOpacity={0.9} stroke="white" strokeWidth={2} />
            <text y={22} textAnchor="middle" className="fill-stone-800 text-[11px]">
              {n.label.length > 28 ? n.label.slice(0, 27) + "…" : n.label}
            </text>
          </g>
        );
      })}
      <g transform={`translate(12,${H - 14})`} className="font-mono text-[9px]">
        <circle r={4} cx={4} cy={-3} fill="#b45309" />
        <text x={12} y={0} className="fill-stone-500">article</text>
        <line x1={58} y1={-3} x2={78} y2={-3} stroke="#d6d3d1" strokeDasharray="3 3" />
        <text x={82} y={0} className="fill-stone-500">mentions</text>
        <line x1={132} y1={-3} x2={152} y2={-3} stroke="#a8a29e" strokeWidth={1.75} />
        <text x={156} y={0} className="fill-stone-500">reported fact</text>
      </g>
    </svg>
  );
}
