"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/button";
import { Disclosure, ExternalLink, Notice } from "@/components/ui";
import type { HistoryMap } from "@/lib/api";
import { formatDate, formatDistance, formatPercent } from "@/lib/format";
import { cancelHistoryMapLoad, loadHistoryMap } from "@/lib/histmap/loader";
import { historyMessages as text } from "@/lib/histmap/messages.ko";
import { useHistoryStore } from "@/lib/histmap/store";
import { useMapStore } from "@/lib/store";

/** "1936–1937"처럼 고친 해의 처음과 끝. 같으면 하나만 */
function revisedYears({ sheets }: HistoryMap): string {
  const years = sheets.map((sheet) => sheet.revised);
  const first = Math.min(...years);
  const last = Math.max(...years);
  return first === last ? String(first) : `${first}–${last}`;
}

/** 지도 이름에서 괄호 안의 설명을 뺀 것. 예: "1:50,000 지형도" */
const shortTitle = ({ title }: HistoryMap): string => title.split(" (")[0] ?? title;

function OpacityControl() {
  const percent = useHistoryStore((state) => Math.round(state.opacity * 100));
  const setOpacity = useHistoryStore((state) => state.setOpacity);

  return (
    <label className="flex min-w-0 items-center gap-1.5 text-[13px]">
      <span aria-hidden="true" className="shrink-0 text-ink-2">
        {text.opacity}
      </span>
      <input
        type="range"
        min={0}
        max={100}
        step={5}
        value={percent}
        aria-label={text.opacityName}
        aria-valuetext={text.opacityValue(percent)}
        title={text.opacityName}
        onChange={(event) => setOpacity(Number(event.target.value) / 100)}
        className="h-8 min-w-0 flex-1 cursor-pointer accent-accent"
      />
      <span aria-hidden="true" className="w-9 shrink-0 text-right tabular-nums text-ink-2">
        {text.opacityValue(percent)}
      </span>
    </label>
  );
}

/** 켠 동안의 알림: 타일 실패, 보이지 않는 축척, 분석 색에 가려짐 */
function ShownNotices({ minZoom }: { minZoom: number }) {
  const tileFailed = useHistoryStore((state) => state.tileFailed);
  const retryTiles = useHistoryStore((state) => state.retryTiles);
  // 래스터 타일의 줌은 지도 줌을 반올림한 값이라, 가장 작은 줌보다 0.5 넘게 작으면 그려지지 않는다.
  const tooFar = useMapStore((state) => state.viewport !== null && Math.round(state.viewport.zoom) < minZoom);
  const painted = useMapStore((state) => state.metaState.status === "ready" && state.viewKind !== "none");

  return (
    <>
      <div role="status">
        {tileFailed ? (
          <p className="m-0 mt-1 flex flex-wrap items-center gap-2 text-[13px] text-warn-ink">
            <span>{text.tileError}</span>
            <Button aria-label={text.tileRetryName} onClick={retryTiles}>
              {text.tileRetry}
            </Button>
          </p>
        ) : null}
        {tooFar ? <p className="m-0 mt-1 text-[13px] text-warn-ink">{text.tooFar}</p> : null}
      </div>
      {painted ? (
        <div className="mt-2 text-[13px]">
          <Notice tone="info">
            <p className="m-0">{text.hidesResults}</p>
          </Notice>
        </div>
      ) : null}
    </>
  );
}

function Details({ map }: { map: HistoryMap }) {
  const [open, setOpen] = useState(false);

  return (
    <Disclosure id="history-map-details" title={text.details} open={open} onToggle={setOpen}>
      <div className="flex flex-col gap-2 text-[13px]">
        <p className="m-0">{map.title}</p>
        <ul className="m-0 flex list-none flex-col gap-1 p-0">
          {map.sheets.map((sheet) => (
            <li key={sheet.id}>
              <span className="font-medium">{text.sheet(sheet.name_ko, sheet.name)}</span>
              <span className="text-ink-2"> · {text.sheetYears(sheet.surveyed, sheet.revised)} · </span>
              <ExternalLink href={sheet.source_url}>
                {/* 공백은 span 밖에 둔다. 안에 두면 이름이 붙여 읽히는 도구가 있다. */}
                <span className="sr-only">{sheet.name_ko}</span> {text.original}
              </ExternalLink>
            </li>
          ))}
        </ul>
        <ul className="m-0 flex list-disc flex-col gap-1 pl-4">
          {map.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <dl className="m-0 text-ink-2">
          <div>
            <dt className="inline">{text.source}: </dt>
            <dd className="m-0 inline">{map.attribution.join(", ")}</dd>
          </div>
          <div>
            <dt className="inline">{text.license}: </dt>
            <dd className="m-0 inline">{map.license}</dd>
          </div>
          <div>
            <dt className="inline">{text.retrieved}: </dt>
            <dd className="m-0 inline">{formatDate(map.retrieved_at)}</dd>
          </div>
        </dl>
      </div>
    </Disclosure>
  );
}

function HistoryGroup({ map }: { map: HistoryMap }) {
  const shown = useHistoryStore((state) => state.shown);
  const setShown = useHistoryStore((state) => state.setShown);
  const { median_m, max_m } = map.position_check;

  return (
    <fieldset className="m-0 mb-3 min-w-0 border-0 p-0">
      <legend className="mb-1 p-0 text-[14px] font-semibold">{text.legend}</legend>
      <label className="flex min-h-8 cursor-pointer items-center gap-2">
        <input
          type="checkbox"
          checked={shown}
          onChange={(event) => setShown(event.target.checked)}
          className="size-4 shrink-0 accent-accent"
        />
        <span>{text.mapName(revisedYears(map), shortTitle(map))}</span>
      </label>
      {/* 켠 때에만 둔다. 분석 결과의 불투명도 조절도 칠할 것이 있을 때만 있다. */}
      {shown ? <OpacityControl /> : null}
      {/* 왜 안 보이는지 알리는 말은 켜는 곳 바로 아래에 둔다. 패널 아래로 밀리면 보이지 않는다. */}
      {shown ? <ShownNotices minZoom={map.tiles.min_zoom} /> : null}
      <p className="m-0 my-2 text-[13px] text-ink-2">
        {text.coverage(formatDistance(median_m), formatDistance(max_m), formatPercent(map.land_covered_percent))}
      </p>
      <Details map={map} />
    </fieldset>
  );
}

/** 과거 지도 묶음. 만들지 않았거나 받는 중이면 자리를 차지하지 않는다. 분석 결과가 없어도 쓸 수 있다. */
export function HistoryControls() {
  const load = useHistoryStore((state) => state.load);

  // 레이어 패널은 닫혀 있어도 화면에 있으므로, 화면을 열 때 한 번 받는다.
  useEffect(() => {
    void loadHistoryMap();
    return cancelHistoryMapLoad;
  }, []);

  if (load.status === "ready") return <HistoryGroup map={load.map} />;
  if (load.status !== "error") return null;
  return (
    <fieldset className="m-0 mb-3 min-w-0 border-0 p-0">
      <legend className="mb-1 p-0 text-[14px] font-semibold">{text.legend}</legend>
      <Notice tone="warn" title={text.loadFailed}>
        <p className="m-0">{load.message}</p>
        <Button className="mt-2" aria-label={text.retryName} disabled={load.retrying} onClick={() => void loadHistoryMap()}>
          {text.retry}
        </Button>
      </Notice>
    </fieldset>
  );
}
