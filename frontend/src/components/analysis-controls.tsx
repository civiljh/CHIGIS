import { AnalysisLegend } from "@/components/analysis-legend";
import { Button } from "@/components/button";
import { DataStatusChip } from "@/components/data-status";
import { Notice } from "@/components/ui";
import type { HeritageTypeKey, Meta } from "@/lib/api";
import { viewSpecOf, type AnalysisViewKind } from "@/lib/analysis-view";
import { useLanguage } from "@/lib/i18n/language";
import { metricOf } from "@/lib/metrics";
import { messages } from "@/lib/messages";
import { loadMeta } from "@/lib/meta-loader";
import { useMapStore, type MetaState } from "@/lib/store";

const text = messages.analysis;

/** 위험도 계열(유형·환경 포함)을 한 묶음으로, 나머지 지표는 따로 둔다. */
const GROUPS: readonly (readonly AnalysisViewKind[])[] = [["risk", "type", "environment"], ["confidence", "uncertainty"], ["none"]];

/** 지금 고른 것의 이름. 범례와 상태 표시줄에 같이 쓴다. */
export function viewName(kind: AnalysisViewKind, heritageType: HeritageTypeKey, meta: Meta): string {
  if (kind !== "type") return kind === "environment" ? text.environmentName : text.options[kind];
  const type = meta.heritage_types.find((item) => item.key === heritageType);
  return text.typeViewName(type?.name ?? heritageType);
}

function ViewChoice({ meta }: { meta: Meta }) {
  const viewKind = useMapStore((state) => state.viewKind);
  const heritageType = useMapStore((state) => state.heritageType);
  const setViewKind = useMapStore((state) => state.setViewKind);
  const setHeritageType = useMapStore((state) => state.setHeritageType);
  // 영어 유형 이름은 길어서 선택 칸을 다음 줄에 넓게 둔다.
  const english = useLanguage() === "en";
  const smallSample = meta.heritage_types.find((item) => item.key === heritageType)?.small_sample === true;

  return (
    <>
      {GROUPS.map((group, index) => (
        <div key={group[0]} className={index > 0 ? "mt-1 border-t border-line pt-1" : undefined}>
          {group.map((kind) => (
            <div
              key={kind}
              className={`flex min-h-8 items-center gap-2 rounded-[3px] px-1 has-[input:checked]:bg-accent-soft${english && kind === "type" ? " flex-wrap" : ""}`}
            >
              <label className="flex min-h-8 min-w-0 flex-1 cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="analysis-view"
                  value={kind}
                  checked={viewKind === kind}
                  onChange={() => setViewKind(kind)}
                  className="size-4 shrink-0 accent-accent"
                />
                <span className={viewKind === kind ? "font-medium" : undefined}>{text.options[kind]}</span>
              </label>
              {kind === "type" ? (
                <select
                  aria-label={text.typeLabel}
                  value={heritageType}
                  onChange={(event) => {
                    setHeritageType(event.target.value as HeritageTypeKey);
                    setViewKind("type");
                  }}
                  className={`h-8 cursor-pointer rounded-[3px] border border-line bg-surface px-1 text-[13px] ${english ? "mb-1 w-full" : "w-[7.5rem] shrink-0"}`}
                >
                  {meta.heritage_types.map((type) => (
                    <option key={type.key} value={type.key}>
                      {type.name}
                    </option>
                  ))}
                </select>
              ) : null}
            </div>
          ))}
        </div>
      ))}
      <p className="m-0 mt-2 text-[13px] text-ink-2">{text.descriptions[viewKind]}</p>
      {viewKind === "type" && smallSample ? <p className="m-0 mt-1 text-[13px] text-warn-ink">{text.smallSample}</p> : null}
    </>
  );
}

function ScaleAndOpacity() {
  const scale = useMapStore((state) => state.scale);
  const setScale = useMapStore((state) => state.setScale);
  const percent = useMapStore((state) => Math.round(state.opacity * 100));
  const setOpacity = useMapStore((state) => state.setOpacity);
  // 영어 단추는 넓어서 한 줄에 두면 불투명도 막대가 눌린다. 영어만, 좁으면 다음 줄로 넘긴다.
  const english = useLanguage() === "en";

  return (
    <div className={`mt-2 flex items-center ${english ? "flex-wrap gap-x-3 gap-y-1" : "gap-3"}`}>
      <div role="group" aria-label={text.scaleLabel} className="flex shrink-0">
        {(["classes", "continuous"] as const).map((value) => (
          <Button
            key={value}
            variant={scale === value ? "selected" : "secondary"}
            aria-pressed={scale === value}
            onClick={() => setScale(value)}
            className="px-2 text-[13px] first:rounded-r-none last:rounded-l-none last:border-l-0"
          >
            {value === "classes" ? text.scaleClasses : text.scaleContinuous}
          </Button>
        ))}
      </div>
      <label className={`flex flex-1 items-center gap-1.5 text-[13px] ${english ? "min-w-28" : "min-w-0"}`}>
        <span className="sr-only">{text.opacity}</span>
        <input
          type="range"
          min={0}
          max={100}
          step={1}
          value={percent}
          aria-valuetext={text.opacityValue(percent)}
          title={text.opacity}
          onChange={(event) => setOpacity(Number(event.target.value) / 100)}
          className="h-8 min-w-0 flex-1 cursor-pointer accent-accent"
        />
        <span aria-hidden="true" className="w-9 shrink-0 text-right tabular-nums text-ink-2">
          {text.opacityValue(percent)}
        </span>
      </label>
    </div>
  );
}

function Legend({ meta }: { meta: Meta }) {
  const viewKind = useMapStore((state) => state.viewKind);
  const heritageType = useMapStore((state) => state.heritageType);
  const scale = useMapStore((state) => state.scale);
  const opacity = useMapStore((state) => state.opacity);
  const spec = viewSpecOf({ kind: viewKind, heritageType });
  if (!spec) return null;

  return (
    <>
      <ScaleAndOpacity />
      <AnalysisLegend
        scale={scale}
        name={viewName(viewKind, heritageType, meta)}
        metric={metricOf(meta, spec.metric)}
        topShare={spec.metric === "risk"}
        opacity={opacity}
      />
    </>
  );
}

function MetaFailure({ state }: { state: Extract<MetaState, { status: "error" }> }) {
  if (state.kind === "not_ready") return <Notice tone="info">{state.message}</Notice>;
  return (
    <Notice tone="warn" title={text.loadFailed}>
      <p className="m-0">{state.message}</p>
      <Button className="mt-2" aria-label={text.retryName} onClick={() => void loadMeta()}>
        {text.retry}
      </Button>
    </Notice>
  );
}

/** 분석 결과를 고르는 묶음. 분석 정보를 받기 전에는 상태만 알린다. */
export function AnalysisControls() {
  const metaState = useMapStore((state) => state.metaState);

  return (
    <fieldset className="m-0 mb-4 min-w-0 border-0 p-0">
      <legend className="mb-1 flex w-full items-center justify-between gap-2 p-0 text-[14px] font-semibold">
        <span>{text.legend}</span>
        {metaState.status === "ready" ? <DataStatusChip status={metaState.meta.analysis.data_status} /> : null}
      </legend>
      {metaState.status === "loading" ? <p className="m-0 text-ink-2">{text.loading}</p> : null}
      {metaState.status === "error" ? <MetaFailure state={metaState} /> : null}
      {metaState.status === "ready" ? (
        <>
          <ViewChoice meta={metaState.meta} />
          <Legend meta={metaState.meta} />
        </>
      ) : null}
    </fieldset>
  );
}
