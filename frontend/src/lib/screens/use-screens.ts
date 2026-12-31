"use client";

import { showsFeature, useFeatures } from "@/lib/features/use-feature";
import { SCREENS, type Screen } from "./list";

/**
 * 지금 보일 화면. 결과가 없거나 아직 모르는 기능의 화면은 빠지고, 결과가 필요 없는 화면은 언제나 남는다.
 * 언어가 바뀌면 다시 그리므로 글은 그릴 때 읽는다.
 */
export function useScreens(): readonly Screen[] {
  const features = useFeatures();
  return SCREENS.filter(({ feature }) => feature === null || showsFeature(features?.[feature] ?? "unknown"));
}
