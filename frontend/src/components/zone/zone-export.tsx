"use client";

/**
 * 구역을 GeoJSON 파일로 내보낸다. 분석 결과는 지금 값으로 분석한 것만 담고,
 * 결과가 없거나 오래된 구역이 있으면 모양과 조건만 담는다고 미리 알린다.
 */
import { useState } from "react";
import { Button } from "@/components/button";
import { downloadFile } from "@/lib/zone/geojson/download";
import { EXPORT_MIME_TYPE, buildZoneFile, exportFileName } from "@/lib/zone/geojson/write";
import { zoneMessages } from "@/lib/zone/messages";
import type { ZoneRecord } from "@/lib/zone/record";
import { reportInputOf } from "@/lib/zone/report-input";
import { isResultCurrent } from "@/lib/zone/request";
import { useZoneStore, type ZoneResult } from "@/lib/zone/store";

const messages = zoneMessages.exporting;

const lacksResult = (zone: ZoneRecord, result: ZoneResult | undefined): boolean =>
  !result || !isResultCurrent(zone, result.request);

/** 알림의 종류와 값. 문장은 그릴 때 지금 언어로 만든다. */
type Outcome = { done: number; blanked: boolean } | { failed: true };

function sentenceOf(outcome: Outcome): string {
  if ("failed" in outcome) return messages.failed;
  return [messages.done(outcome.done), ...(outcome.blanked ? [messages.blanked] : [])].join(" ");
}

/** 파일을 만들어 받고, 화면에 알릴 말을 갖는다. */
function useExport() {
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  function exportZones(zones: readonly ZoneRecord[]) {
    try {
      const file = buildZoneFile(zones.map((zone) => ({ zone, analysis: reportInputOf(zone.id)?.analysis ?? null })));
      downloadFile(file.text, exportFileName(new Date()), EXPORT_MIME_TYPE);
      setOutcome({ done: zones.length, blanked: file.blanked });
    } catch {
      // 오류 문장에는 좌표가 있을 수 있어 남기지 않는다.
      setOutcome({ failed: true });
    }
  }
  return { message: outcome ? sentenceOf(outcome) : "", exportZones };
}

const NOTE = "m-0 basis-full text-[13px]";

function Status({ message }: { message: string }) {
  return (
    <p role="status" className={message ? NOTE : "sr-only"}>
      {message}
    </p>
  );
}

/** 버튼과 안내를 낸다. 쓰는 쪽의 줄바꿈 상자 안에 놓는다. */
export function ZoneExportOne({ zone }: { zone: ZoneRecord }) {
  const result = useZoneStore((state) => state.results[zone.id]);
  const { message, exportZones } = useExport();
  return (
    <>
      <Button onClick={() => exportZones([zone])}>{messages.one}</Button>
      {lacksResult(zone, result) ? <p className={`${NOTE} text-ink-2`}>{messages.noResult}</p> : null}
      <Status message={message} />
    </>
  );
}

export function ZoneExportAll() {
  const zones = useZoneStore((state) => state.zones);
  const results = useZoneStore((state) => state.results);
  const { message, exportZones } = useExport();
  const without = zones.filter((zone) => lacksResult(zone, results[zone.id])).length;
  return (
    <div className="mt-2 flex flex-wrap gap-1">
      <Button onClick={() => exportZones(zones)}>{messages.all}</Button>
      {without > 0 ? <p className={`${NOTE} text-ink-2`}>{messages.someWithoutResult(without)}</p> : null}
      <Status message={message} />
    </div>
  );
}
