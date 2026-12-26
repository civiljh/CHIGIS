/**
 * 주소 자료의 요약으로 만드는 두 항목: "한계점"의 주소로 찾은 자리, "자료 출처"의 주소 찾기에 쓴 자료.
 * 자료를 만들지 않았거나 받는 중이면 자리를 차지하지 않고, 받지 못하면 알리고 다시 시도하게 한다.
 */
import { useId } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import type { AddressDataSource, AddressPlaceShare, AddressSummary } from "@/lib/api/address-summary";
import { formatCount, formatDate, formatPercent } from "@/lib/format";
import { retryAddressSummary, useAddressSummaryStore } from "@/lib/info/address-load";
import { FEW_SAMPLES, shownPlaces, testRows } from "@/lib/info/content";
import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";
import { InfoItem } from "./info-item";

const TABLE = "w-full table-fixed border-collapse text-left tabular-nums";
const CAPTION = "mb-1 text-left text-[13px] text-ink-2";
const COLUMN = "break-keep py-1 pr-2 align-bottom text-[13px] font-normal text-ink-2";
const CELL = "py-1 pr-1 align-top";

function Failed({ retrying }: { retrying: boolean }) {
  const text = infoMessages.address;
  return (
    <Notice tone="warn">
      <p className="m-0">{text.failed}</p>
      <Button className="mt-2" aria-label={text.retryName} disabled={retrying} onClick={retryAddressSummary}>
        {text.retry}
      </Button>
    </Notice>
  );
}

function basisName({ source, within_m }: AddressPlaceShare): string {
  const names = infoMessages.address.basis;
  if (source === "official") return names.official;
  if (source === "area") return names.area;
  const meters = formatCount(within_m ?? 0);
  return source === "building" ? names.building(meters) : names.estimate(meters);
}

function PlaceTable({ summary }: { summary: AddressSummary }) {
  const text = infoMessages.address;
  return (
    <table className={TABLE}>
      <caption className={CAPTION}>{text.placesCaption(formatCount(summary.address_count))}</caption>
      <thead>
        <tr className="border-b border-line">
          <th scope="col" className={COLUMN}>
            {text.columns.basis}
          </th>
          <th scope="col" className={`${COLUMN} w-20`}>
            {text.columns.count}
          </th>
          <th scope="col" className={`${COLUMN} w-16`}>
            {text.columns.percent}
          </th>
        </tr>
      </thead>
      <tbody>
        {shownPlaces(summary).map((place) => (
          <tr key={`${place.source}-${place.within_m}`} className="border-b border-line">
            <th scope="row" className={`${CELL} break-keep font-medium`}>
              {basisName(place)}
            </th>
            <td className={CELL}>{formatCount(place.count)}</td>
            <td className={CELL}>{formatPercent(place.percent)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** 값이 없는 칸 */
function Missing() {
  return (
    <>
      <span aria-hidden="true">–</span>
      <span className="sr-only">{infoMessages.address.noValue}</span>
    </>
  );
}

/** 시험 하나의 결과. 든 수가 적으면 판단하기 어렵다고 함께 적는다. */
function Result({ count, value }: { count: number; value: string }) {
  return (
    <>
      <span className="block">{value}</span>
      {count < FEW_SAMPLES ? (
        <span className="block break-keep text-[13px] font-semibold">{infoMessages.address.fewSamples}</span>
      ) : null}
    </>
  );
}

function TestTable({ summary }: { summary: AddressSummary }) {
  const text = infoMessages.address;
  return (
    <table className={TABLE}>
      <caption className={CAPTION}>{text.testsCaption}</caption>
      <thead>
        <tr className="border-b border-line">
          <th scope="col" className={`${COLUMN} w-13`}>
            {text.testColumns.distance}
          </th>
          <th scope="col" className={COLUMN}>
            {text.testColumns.hidden}
          </th>
          <th scope="col" className={COLUMN}>
            {text.testColumns.independent}
          </th>
        </tr>
      </thead>
      <tbody>
        {testRows(summary).map(({ distance, hidden, independent }) => (
          <tr key={distance} className="border-b border-line">
            <th scope="row" className={`${CELL} font-medium`}>
              {text.distance(formatCount(distance))}
            </th>
            <td className={CELL}>
              {/* 든 수가 0인 줄은 비율이 없다(`null`). 0%로 적지 않는다. */}
              {hidden && hidden.inside_percent !== null ? (
                <Result count={hidden.count} value={formatPercent(hidden.inside_percent)} />
              ) : (
                <Missing />
              )}
            </td>
            <td className={CELL}>
              {independent && independent.count > 0 ? (
                <Result
                  count={independent.count}
                  value={text.inside(formatCount(independent.count), formatCount(independent.inside_count))}
                />
              ) : (
                <Missing />
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** "한계점" 안의 항목: 주소로 찾은 자리가 어디까지 맞는지 */
export function AddressPlaceItem() {
  const load = useAddressSummaryStore((state) => state.load);
  if (load.status !== "ready" && load.status !== "error") return null;

  return (
    <InfoItem title={infoMessages.address.heading}>
      {load.status === "error" ? (
        <Failed retrying={load.retrying} />
      ) : (
        <div className="space-y-3">
          <PlaceTable summary={load.summary} />
          <TestTable summary={load.summary} />
          <ul className="m-0 list-disc space-y-1 pl-5">
            {load.summary.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </div>
      )}
    </InfoItem>
  );
}

/** 기준일은 자료마다 적은 모양이 다르다. 날짜나 일시로 읽히면 다른 날짜와 같게 적는다. */
function basisDate(value: string): string {
  return /^\d{4}-\d{2}-\d{2}(T|$)/.test(value) ? formatDate(value) : value;
}

function SourceList({ sources, labelledBy }: { sources: readonly AddressDataSource[]; labelledBy: string }) {
  const text = infoMessages.sources;
  return (
    <ul aria-labelledby={labelledBy} className="m-0 list-none p-0">
      {sources.map((source) => (
        <li key={source.dataset_id} className="border-t border-line py-1.5 first:border-t-0">
          <p className="m-0 font-medium">{source.title}</p>
          {source.attribution.length > 0 ? (
            source.attribution.map((line) => (
              <p key={line} className="m-0 whitespace-pre-line break-words">
                {line}
              </p>
            ))
          ) : (
            <p className="m-0 text-ink-2">{messages.info.data.noAttribution}</p>
          )}
          <p className="m-0 text-[13px] text-ink-2">
            {source.valid_time === null ? text.noBasisDate : text.basisDate(basisDate(source.valid_time))}
          </p>
        </li>
      ))}
    </ul>
  );
}

/** "자료 출처" 안의 항목: 주소 찾기에 쓴 자료 */
export function AddressSourcesItem() {
  const load = useAddressSummaryStore((state) => state.load);
  const headingId = useId();
  if (load.status !== "ready" && load.status !== "error") return null;

  return (
    <InfoItem title={infoMessages.sources.addressHeading} headingId={headingId}>
      {load.status === "error" ? (
        <Failed retrying={load.retrying} />
      ) : (
        <SourceList sources={load.summary.sources} labelledBy={headingId} />
      )}
    </InfoItem>
  );
}
