import type { SourceInfo, TerrainValue } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";
import { findSource } from "@/lib/cell-evidence/sources";
import { formatMeasure } from "@/lib/format";

export interface TerrainListProps {
  terrain: readonly TerrainValue[];
  sources: readonly SourceInfo[];
}

export function TerrainList({ terrain, sources }: TerrainListProps) {
  return (
    <dl className="m-0">
      {terrain.map((item) => (
        <div
          key={item.key}
          className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 border-t border-line py-1.5 first:border-t-0"
        >
          <dt>{item.name}</dt>
          <dd className="m-0 text-right font-medium tabular-nums">{formatMeasure(item.value, item.unit)}</dd>
          <dd className="col-span-2 m-0 min-w-0 break-words text-[13px] text-ink-2">
            {evidenceMessages.terrain.source(findSource(sources, item.source_id).title)}
          </dd>
        </div>
      ))}
    </dl>
  );
}
