/** 점수의 근거와 검증 안내의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다. */
import type { Shape } from "@/lib/i18n/localized";
import { plural } from "@/lib/zone/plural";
import type { evidenceKo } from "./messages.ko";

export const evidenceEn: Shape<typeof evidenceKo> = {
  heading: "Basis of the score",

  copy: {
    button: "Copy cell ID",
    copied: "Cell ID copied.",
    failed: "Could not copy the cell ID. Select it and copy it yourself.",
  },

  meta: {
    loading: "Loading the basis of the score.",
    failed: "The basis of the score cannot be shown.",
  },

  sections: {
    types: "Results and evidence by type",
    confidence: "Why confidence points were deducted",
    terrain: "Terrain values",
    missing: "Data that could not be used",
    sources: "Limitations and sources",
  },

  types: {
    listLabel: "Scores by heritage type",
    overall: "Overall risk is the average of the four types' scores, weighted by the number of sites and then turned into a rank within Gyeongju.",
    show: "Show evidence",
    average: (names: string) => `This is the average of ${names} with equal weight, turned into a rank within Gyeongju.`,
    single: (name: string) => `Calculated from ${name} only and turned into a rank within Gyeongju.`,
    smallSample: (count: string) =>
      `There ${plural(count, "is", "are")} only ${count} designated heritage ${plural(count, "site", "sites")}, so this was calculated from distance only.`,
    rankOnly: "The score is a rank within Gyeongju.",
  },

  environment: {
    below: (max: string) => `under ${max}`,
    atLeast: (min: string) => `${min} or more`,
    between: (min: string, max: string) => `${min} to under ${max}`,
    shares: (site: string, area: string, range: string) =>
      `${site} of this type's heritage sites and ${area} of the city area are in the same range (${range}).`,
    sharesNoRange: (site: string, area: string) =>
      `${site} of this type's heritage sites and ${area} of the city area are in the same range.`,
    rangeOnly: (range: string) => `Range: ${range}`,
    noData: "There is no data to compare.",
    more: "Conditions with relatively more heritage sites",
    less: "Conditions with relatively fewer heritage sites",
    same: "Conditions with no difference",
    siteBar: "Heritage sites",
    areaBar: "City area",
    boundaryNote: "The value is rounded, so it can look the same as the end of the range.",
  },

  proximity: {
    nearest: (distance: string) => `${distance} to the nearest heritage site of the same type`,
    overlaps: "This cell overlaps an area of a heritage site of the same type.",
    farNote: "The score may be low only because there is no known heritage site nearby.",
    farNoteEnvironment: "Check the environmental similarity too.",
  },

  rule: {
    grade: (grade: number) => `Grade ${grade} of 5`,
    hint: "The closer to 5, the more archaeological sites had this condition in that study.",
    source: "Source",
    caveat:
      "These are rules from a study of prehistoric settlement sites in Ulsan and are not fitted to Silla heritage. Their effect could not be confirmed with designated heritage.",
  },

  confidence: {
    intro: "Data confidence is 100 minus the deductions below.",
    caption: "Confidence deductions",
    reason: "Reason for deduction",
    points: "Deduction",
    remaining: "Points left",
    start: "Start",
    total: "Data confidence",
    city: "Applies to the whole city",
    cell: "Applies to this cell",
    none: "No deductions",
    mismatch: "The deductions do not add up to the score, so the step-by-step subtraction is not shown.",
    rule: "The size of each deduction is a published judgment rule, not a measured value.",
    correlation:
      "Risk and confidence are calculated separately, but both use the distance to known heritage sites, so they tend to rise together.",
    count: (count: number) => `${count} ${plural(count, "deduction", "deductions")}`,
  },

  terrain: {
    source: (title: string) => `Original: ${title}`,
  },

  missing: {
    note: "Values were not estimated to fill the gaps.",
    empty: "No data is listed as unused.",
    count: (count: number) => `${count} ${plural(count, "item", "items")}`,
  },

  sources: {
    limitations: "Limitations",
    datasets: "Data used for this cell",
    retrieved: (date: string) => `Collected ${date}`,
    noRetrieved: "No collection record",
    noAttribution: "There is no attribution text to show.",
    analysis: "Analysis information",
    analysisId: "Analysis ID",
    analyzedOn: "Analyzed on",
    modelVersion: "Model version",
  },

  validation: {
    heading: "How the results were checked",
    notDone: "This analysis was made without validation.",
    method: (method: string, sites: string, blocks: string) =>
      `Method: ${method}. The check covers ${sites} heritage sites, split into the ${blocks} blocks that contain them.`,
    procedure: (buffer: string) =>
      `For each block, we hid the heritage inside it and any heritage within ${buffer} of that heritage, ran the calculation again, and checked whether the block's heritage fell on high-scoring land.`,
    procedureNoBuffer:
      "For each block, we hid the heritage inside it, ran the calculation again, and checked whether the block's heritage fell on high-scoring land.",
    mainHeading: "Share of hidden heritage that fell in the top areas",
    mainCaption: (interval: string) =>
      `Share of hidden heritage that fell in the top-scoring areas. The lower line is the ${interval}% range.`,
    farHeading: "When no known heritage is nearby",
    farCaption: (area: string, interval: string) =>
      `Share that fell in the top ${area} of the area when no known heritage is nearby. The lower line is the ${interval}% range.`,
    farExplain: "These results also leave out heritage within this distance of the hidden heritage.",
    random: (percent: string) => `Choosing at random would give ${percent}.`,
    belowRandom: "Below random",
    findings: "What the results mean",
    caveats: "Points to note",
    noValue: "No value",
    columns: {
      area: "Top area",
      distance: "Distance left out",
      full: "Full index",
      proximity: "Proximity only",
      random: "Random",
      environment: "Environmental similarity only",
    },
  },

  comparison: {
    heading: "Results with machine learning models instead",
    summary: "Not used in the risk",
    replaced: (models: string) =>
      `We replaced environmental similarity with ${models} and checked the results in the same way.`,
    notUsed: "These models are not used in the risk shown now.",
    scope: (buffer: string) =>
      `The two tables below show the results of the full index, calculated after also leaving out heritage within ${buffer} of the hidden heritage.`,
    noTables: (buffer: string) =>
      `There are no results calculated after also leaving out heritage within ${buffer} of the hidden heritage, so the tables cannot be shown.`,
    tableHeading: (area: string) => `Share of heritage that fell in the top ${area} of the area`,
    columns: {
      model: "Model",
      captured: (interval: string) => `Share and ${interval}% range`,
      difference: (interval: string) => `Difference from the current method (pp) and ${interval}% range`,
    },
    points: (value: string) => `${value} pp`,
    pointsRange: (low: string, high: string) => `${low} to ${high} pp`,
    baseline: "Baseline",
    noDifference: "Cannot say there is a difference",
    spread:
      "Even when a range does not include 0, a difference smaller than the change from a different random seed alone is not read as a difference between models. That change is described in the interpretation below.",
    adoption: {
      heading: "Adoption rule",
      result: (name: string, verdict: string) => `${name}: ${verdict}`,
      met: "Met",
      unmet: "Not met",
      notApplied: "Even if a model met the rule, it was not applied to this analysis.",
    },
  },
};
