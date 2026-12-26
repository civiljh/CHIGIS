/** 지도 그림과 그 아래의 기호, 축척 막대, 방위, 출처. 그림은 `useMapPicture`가 만든다. */
import type { ReactNode } from "react";
import { LevelSwatch } from "@/components/ui";
import type { Meta } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { DEFAULT_OPACITY, REFERENCE_COLORS } from "@/lib/map/layer-specs";
import { messages as screenMessages } from "@/lib/messages";
import { metricOf, rangeLabel } from "@/lib/metrics";
import { MAP_PICTURE } from "@/lib/report/map-picture";
import { reportMessages } from "@/lib/report/messages";
import type { MapImage } from "./render-map-image";
import type { MapPictureState } from "./use-map-picture";

const words = reportMessages.map;
const { casing, outline, selection, boundary } = REFERENCE_COLORS;

/** 배경 그래픽을 끄고 인쇄해도 남도록 기호는 SVG로 그린다. */
function Symbol({ children }: { children: ReactNode }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 20 12" className="h-3 w-5 shrink-0">
      {children}
    </svg>
  );
}

const box = { x: 2, y: 1.5, width: 16, height: 9 } as const;

/** 이름은 그릴 때 읽는다(언어가 바뀌면 따라 바뀐다). */
type MapSymbol = readonly [name: () => string, symbol: ReactNode];

const WATER: MapSymbol = [
  () => screenMessages.analysis.notAnalyzed,
  // 지도의 수면 빗금(hatchPattern)과 같은 색과 기울기
  <Symbol key="water">
    <rect x="1" y="1" width="18" height="10" fill="rgb(205 215 218 / 0.7)" />
    <path d="M1 5L5 1M1 11L11 1M7 11L17 1M13 11L19 5" stroke="rgb(108 122 128)" strokeWidth="1.2" />
  </Symbol>,
];

/**
 * 시 경계가 보일 때만 적는다. 색을 칠하지 않은 곳은 기호 없이 글로 적는다
 * (격자 중심이 경계 밖인 칸은 분석하지 않아 색이 없다).
 */
const OUTSIDE: readonly MapSymbol[] = [
  [
    () => screenMessages.references.boundary,
    // 지도 화면의 참고 레이어 기호와 같은 선
    <Symbol key="boundary">
      <path d="M1 6h18" fill="none" stroke={boundary} strokeWidth="2" strokeDasharray="5 2" />
    </Symbol>,
  ],
  [() => words.outside, null],
];

const SYMBOLS: readonly MapSymbol[] = [
  [
    () => screenMessages.references.designated,
    <Symbol key="designated">
      <rect {...box} fill="none" stroke={casing} strokeWidth="3" />
      <rect {...box} fill="none" stroke={outline} strokeWidth="1.5" />
    </Symbol>,
  ],
  [
    () => screenMessages.references.protection,
    <Symbol key="protection">
      <rect {...box} fill="none" stroke={outline} strokeWidth="1.5" strokeDasharray="3 2" />
    </Symbol>,
  ],
  [
    () => words.zone,
    // 그림의 구역 선과 같은 굵기다. 선이 잘리지 않게 다른 기호보다 조금 낮은 상자를 쓴다.
    <Symbol key="zone">
      <rect x="2" y="2" width="16" height="8" fill="none" stroke={casing} strokeWidth="7" />
      <rect x="2" y="2" width="16" height="8" fill="none" stroke={selection} strokeWidth="3.5" />
    </Symbol>,
  ],
];

/** 줌이 낮을 때 지도에 함께 보이는 위치 점 */
const POINT: MapSymbol = [
  () => words.heritagePoint,
  <Symbol key="point">
    <circle cx="10" cy="6" r="3.5" fill={casing} stroke={outline} strokeWidth="1.25" />
  </Symbol>,
];

function MapKey({ meta, image }: { meta: Meta; image: Extract<MapImage, { status: "ready" }> }) {
  const language = useLanguage();
  const { classes } = metricOf(meta, "risk");
  const symbols = [WATER, ...(image.boundary ? OUTSIDE : []), ...SYMBOLS, ...(image.heritagePoints ? [POINT] : [])];
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
      <span className="font-medium">{screenMessages.analysis.options.risk}</span>
      <ul aria-label={words.legend} className="contents list-none">
        {[...classes].reverse().map((item) => (
          <li key={item.level} className="flex items-center gap-1">
            <LevelSwatch metric="risk" level={item.level} mapOpacity={DEFAULT_OPACITY} />
            <span>{mixedText(item.label, language)}</span>
            <span className="tabular-nums text-ink-2">{rangeLabel(item, classes)}</span>
          </li>
        ))}
        {symbols.map(([name, symbol]) => (
          <li key={name()} className="flex items-center gap-1">
            {symbol}
            <span>{name()}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Picture({ image, meta, previous }: { image: Extract<MapImage, { status: "ready" }>; meta: Meta; previous: boolean }) {
  const language = useLanguage();
  return (
    <figure className="report-keep m-0">
      {previous ? <p className="m-0 mb-1 text-[13px] text-ink-2">{reportMessages.currentAnalysisNote}</p> : null}
      {/* 브라우저에서 만든 data: 그림이라 next/image가 할 일이 없다. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={image.src}
        alt={words.alt(image.boundary)}
        width={MAP_PICTURE.width}
        height={MAP_PICTURE.height}
        className="report-map-width block h-auto w-full border border-line"
      />
      {image.basemapMissing ? <p className="m-0 mt-1 text-[13px]">{words.basemapMissing}</p> : null}
      <figcaption className="mt-1 flex flex-col gap-1 text-[13px]">
        {/* 막대의 길이는 그림 너비에 대한 비율이라, 이 줄과 그림의 너비가 같아야 맞는다. */}
        <div className="report-map-width flex items-end gap-1">
          <span aria-hidden="true" className="h-1.5 shrink-0 border-x border-b border-ink" style={{ width: `${image.scale.percent}%` }} />
          <span className="tabular-nums leading-none">
            <span className="sr-only">{words.scale} </span>
            {image.scale.label}
          </span>
          <span className="ml-auto leading-none">{words.north}</span>
        </div>
        <MapKey meta={meta} image={image} />
        <p className="m-0 text-ink-2 wrap-anywhere">{mixedText(`${words.attribution}: ${image.attribution}`, language)}</p>
      </figcaption>
    </figure>
  );
}

function Placeholder({ text, pending = false }: { text: string; pending?: boolean }) {
  return (
    <figure className="report-keep m-0">
      <div
        className={`flex items-center justify-center rounded-[3px] border border-dashed border-ink-2 px-3 text-center text-[13px] text-ink-2 ${pending ? "aspect-[680/440]" : "h-32"}`}
      >
        <p className="m-0">{text}</p>
      </div>
    </figure>
  );
}

export function ReportMap({ picture, meta, previous }: { picture: MapPictureState; meta: Meta | null; previous: boolean }) {
  if (picture.status === "pending") return <Placeholder pending text={words.preparing} />;
  if (picture.status === "failed") {
    const reason = words.reasons[picture.reason];
    return <Placeholder text={picture.reason === "meta" ? reason : `${words.unavailable} ${reason}`} />;
  }
  // 그림은 분석 정보를 받은 뒤에만 만든다.
  if (!meta) return <Placeholder pending text={words.preparing} />;
  return <Picture image={picture} meta={meta} previous={previous} />;
}
