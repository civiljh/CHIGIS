"use client";

import { useCallback } from "react";
import type { RequestOptions } from "@/lib/api";
import { formatCount } from "@/lib/format";
import { frameOf, getBoundary, type Line } from "@/lib/graph/boundary";
import { graphMessages } from "@/lib/graph/messages";
import type { GraphIndex } from "@/lib/graph/model";
import { useRequest } from "@/lib/quality/use-request";

const text = graphMessages.location;

interface Points {
  index: GraphIndex;
  /** 고른 유산. 이름을 골랐으면 null */
  selected: string | null;
  connected: readonly string[];
}

/** 점의 크기는 그림 폭 1000 기준이다. */
const RADIUS = { all: 5, connected: 9, selected: 13 } as const;

function Figure({ lines, index, selected, connected }: Points & { lines: readonly Line[] }) {
  const frame = frameOf(lines);
  const outline = lines
    .map((line) =>
      line
        .map(([lon, lat], at) => {
          const { x, y } = frame.point(lon, lat);
          return `${at === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
        })
        .join(""),
    )
    .join("");
  const dot = (code: string) => {
    const site = index.heritage.get(code)!;
    return frame.point(site.lon, site.lat);
  };
  return (
    <figure className="m-0 mt-2">
      <svg
        role="img"
        aria-label={text.figure(formatCount(connected.length))}
        viewBox={`0 0 ${frame.width} ${frame.height.toFixed(1)}`}
        className="block h-auto w-full max-w-[22rem]"
      >
        <path d={outline} fill="none" strokeWidth="1.2" vectorEffect="non-scaling-stroke" className="stroke-ink-2" />
        {index.result.heritage.map((site) => {
          const { x, y } = frame.point(site.lon, site.lat);
          return <circle key={site.code} cx={x} cy={y} r={RADIUS.all} data-dot="all" className="fill-line" />;
        })}
        {connected.map((code) => {
          const { x, y } = dot(code);
          return <circle key={code} cx={x} cy={y} r={RADIUS.connected} data-dot="connected" className="fill-ink" />;
        })}
        {selected === null ? null : (
          <circle
            cx={dot(selected).x}
            cy={dot(selected).y}
            r={RADIUS.selected}
            data-dot="selected"
            strokeWidth="2"
            vectorEffect="non-scaling-stroke"
            className="fill-accent stroke-ink"
          />
        )}
      </svg>
      <figcaption className="mt-1 flex flex-wrap gap-x-3 text-[13px] text-ink-2">
        <span>{text.all}</span>
        {connected.length === 0 ? null : <span>{text.connected}</span>}
        {selected === null ? null : <span>{text.selected}</span>}
      </figcaption>
    </figure>
  );
}

/** 배경지도 없이 경계와 점만 그린다. 점은 누를 수 없다. 늘 시 전체를 보인다. */
export function LocationFigure({ boundaryUrl, ...points }: Points & { boundaryUrl: string }) {
  const load = useCallback((options: RequestOptions) => getBoundary(boundaryUrl, options), [boundaryUrl]);
  const { state } = useRequest(load);

  if (state.status === "loading") {
    return (
      <p role="status" className="m-0 mt-2 text-ink-2">
        {text.loading}
      </p>
    );
  }
  if (state.status === "failed") return <p className="m-0 mt-2 text-ink-2">{text.failed}</p>;
  return <Figure lines={state.data} {...points} />;
}
