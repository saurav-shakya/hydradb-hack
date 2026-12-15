"use client";

import { useEffect, useRef, useState } from "react";
import { api, type EntityRef } from "@/lib/api";

/** Type a name, pick an entity from the workspace's graph. */
export function EntityPicker({
  workspace,
  value,
  onPick,
  placeholder = "Find a person, company, event…",
}: {
  workspace: string;
  value?: EntityRef | null;
  onPick: (e: EntityRef) => void;
  placeholder?: string;
}) {
  const [q, setQ] = useState(value?.name ?? "");
  const [hits, setHits] = useState<EntityRef[]>([]);
  const [open, setOpen] = useState(false);
  const seq = useRef(0);

  useEffect(() => setQ(value?.name ?? ""), [value?.id, value?.name]);

  useEffect(() => {
    if (q.trim().length < 2 || q === value?.name) {
      setHits([]);
      return;
    }
    const n = ++seq.current;
    const t = setTimeout(async () => {
      try {
        const found = await api.search(workspace, q.trim());
        if (n === seq.current) setHits(found);
      } catch {
        if (n === seq.current) setHits([]);
      }
    }, 180);
    return () => clearTimeout(t);
  }, [q, workspace, value?.name]);

  return (
    <div className="relative">
      <input
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        placeholder={placeholder}
        className="w-full rounded-lg border border-stone-300 bg-white px-4 py-3 text-stone-900 shadow-sm outline-none focus:border-amber-500"
      />
      {open && hits.length > 0 && (
        <ul className="absolute z-20 mt-1 w-full overflow-hidden rounded-lg border border-stone-200 bg-white shadow-lg">
          {hits.map((h) => (
            <li key={h.id}>
              <button
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onPick(h);
                  setQ(h.name);
                  setOpen(false);
                }}
                className="flex w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-amber-50"
              >
                <span className="text-stone-900">{h.name}</span>
                <span className="font-mono text-xs text-stone-400">{h.type}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
