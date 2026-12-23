import type { SourceInfo } from "@/lib/api";

/** 분석에 쓴 자료(`meta.sources`)에서 찾는다. 없으면 서버가 하듯이 자료 번호를 제목으로 둔다(API.md 3장). */
export function findSource(sources: readonly SourceInfo[], datasetId: string): SourceInfo {
  return (
    sources.find((source) => source.dataset_id === datasetId) ?? {
      dataset_id: datasetId,
      title: datasetId,
      attribution: [],
      retrieved_at: null,
    }
  );
}
