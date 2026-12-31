/**
 * 자료 품질 화면의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다.
 * 자료의 문장(주의 사항, 검사 설명, 이유)은 서버가 준 그대로 보인다.
 */
import type { Shape } from "@/lib/i18n/localized";
import { plural } from "@/lib/zone/plural";
import type { qualityKo } from "./messages.ko";

export const qualityEn: Shape<typeof qualityKo> = {
  title: "Data quality and terms of use",
  documentTitle: "Data quality and terms of use · CHIGIS",
  back: "Back to map",
  guide: [
    "Shows the sources, check results and missing values of the data used in the analysis.",
    "The check results point out where to be careful when reading the data. No combined quality score is made.",
  ],
  infoLink: "See data quality and terms of use in detail",
  unknown: "Unknown",
  notFetched: "Not retrieved yet",
  noAttribution: "There is no attribution text to show.",
  loading: "Loading.",
  retry: "Try again",
  unexpected: "Could not load the data.",
  datasets: {
    failed: "Could not load the dataset list.",
    retryName: "Try again: dataset list",
    empty: "No datasets are registered.",
  },
  meta: { failed: "Could not load the analysis information.", retryName: "Try again: analysis information" },
  table: {
    heading: "At a glance",
    caption: "Provider, retrieval date, reference time, quantity, terms of use and check results for each dataset",
    dataset: "Dataset",
    columns: {
      org: "Provider",
      retrieved: "Retrieved",
      validTime: "Reference time",
      count: "Quantity",
      license: "Terms of use",
      checks: "Checks",
    },
  },
  license: {
    confirmed: "Confirmed",
    unconfirmed: "Not confirmed",
  },
  recordCount: (count: string, unit: string) => `${count} ${plural(count, unit.replace(/s$/, ""), unit)}`,
  counts: (warn: number, fail: number, pass: number) => `Needs checking ${warn} · Failed ${fail} · Passed ${pass}`,
  groups: {
    used: "Data used in the analysis",
    unused: "Data not used in the analysis",
    unusedNote: "Not used in the risk calculation.",
  },
  details: {
    heading: "Details of each dataset",
    toggle: "Details",
    rows: {
      use: "Use",
      exclusion: "Why it is not used",
      extent: "Coverage",
      crs: "Coordinate system",
      processingCrs: "Coordinate system used here",
      processing: "Processing",
      geometry: "Geometry type",
      resolution: "Resolution",
      positionError: "Position error",
      status: "Data status",
      license: "Terms of use (original)",
      attribution: "Attribution",
      notes: "Cautions",
      source: "Source link",
    },
    noCoordinates: "Coordinates not used",
    status: {
      real: "Real data",
      experimental: "Experimental data",
      simulated: "Simulated data",
      unknown: "Data status not confirmed",
    },
  },
  checks: {
    heading: "Check results",
    status: { fail: "Failed", warn: "Needs checking", pass: "Passed" },
    expected: (value: string) => `Expected: ${value}`,
    passed: (count: number) => `${count} ${plural(count, "check", "checks")} passed`,
    showRest: (count: number) => `Show ${count} more`,
    hideRest: "Show only the first 10",
    partial: (omitted: number) => `Only part is shown. There ${plural(omitted, "is", "are")} ${omitted} more.`,
  },
  missing: {
    heading: "Inputs left out of the analysis",
    lead: "Missing data was not filled in with estimates. To see which items lowered data confidence because data is missing, click a cell on the map.",
    none: "No inputs were left out of the analysis.",
  },
};
