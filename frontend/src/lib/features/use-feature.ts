"use client";

/**
 * 후속 기능의 결과가 있는지. 여러 화면이 함께 쓰며 페이지마다 한 번만 요청한다(언어가 바뀌면 다시 받는다).
 * 아직 모르거나 받지 못하면 `"unknown"`이고, 그때는 그 기능으로 가는 링크를 보이지 않는다.
 */
import { useEffect } from "react";
import { create } from "zustand";
import { ApiError } from "@/lib/api";
import { getFeatures, type FeatureName, type FeatureStatus, type Features } from "@/lib/api/features";
import { useLanguage, type Language } from "@/lib/i18n/language";

export type FeatureState = FeatureStatus | "unknown";

const useStore = create<{ features: Features | null }>(() => ({ features: null }));

/** 요청한 언어. 아직 요청하지 않았으면 null */
let requested: Language | null = null;
/** 다시 요청을 시작할 때마다 늘린다. 앞선 요청의 늦은 답을 버리는 데 쓴다. */
let generation = 0;

/** 화면이 닫혀도 끊지 않는다. 다른 화면이 같은 요청의 답을 함께 쓴다. 받지 못하면 앞의 답을 둔다. */
function loadOnce(language: Language): void {
  if (requested === language) return;
  requested = language;
  generation += 1;
  const mine = generation;
  getFeatures().then(
    (features) => {
      if (mine === generation) useStore.setState({ features });
    },
    (error: unknown) => {
      // 상태는 "unknown"으로 남는다. 통신 모듈이 만들지 않은 오류만 개발자가 볼 수 있게 남긴다.
      if (!(error instanceof ApiError)) console.error("기능 상태를 확인하지 못했습니다.", error);
    },
  );
}

function useLoadFeatures(): void {
  const language = useLanguage();
  useEffect(() => {
    loadOnce(language);
  }, [language]);
}

export function useFeature(name: FeatureName): FeatureState {
  useLoadFeatures();
  return useStore((state) => state.features?.[name] ?? "unknown");
}

/** 기능 상태 전부. 아직 모르거나 받지 못하면 null이다. 여러 기능을 함께 보는 화면 목록이 쓴다. */
export function useFeatures(): Features | null {
  useLoadFeatures();
  return useStore((state) => state.features);
}

/** 그 기능으로 가는 링크를 보일지. 깨진 결과는 그 화면이 이유를 말하므로 보인다. */
export function showsFeature(state: FeatureState): boolean {
  return state === "available" || state === "broken";
}

/** 시험에서만 쓴다. 다음 `useFeature`가 다시 요청하게 한다. */
export function resetFeatures(): void {
  generation += 1;
  requested = null;
  useStore.setState({ features: null });
}
