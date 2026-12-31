/** 개발 대안 비교 화면의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다. */
import { compareEn } from "@/lib/compare/messages.en";
import type { Shape } from "@/lib/i18n/localized";
import { messagesEn } from "@/lib/messages.en";
import { zoneEn } from "@/lib/zone/messages.en";
import { plural } from "@/lib/zone/plural";
import type { alternativeKo } from "./messages.ko";

const result = zoneEn.result;
const rows = compareEn.rows;

/** 수에 맞는 낱말. "1 zone", "2 zones" */
const zonesOf = (count: number | string) => `${count} ${plural(count, "zone", "zones")}`;
const alternativesOf = (count: number) => `${count} ${plural(count, "alternative", "alternatives")}`;

export const alternativeEn: Shape<typeof alternativeKo> = {
  documentTitle: "Compare alternatives · CHIGIS",
  title: "Compare alternatives",
  back: "Back to map",
  guide: {
    first:
      "Group zones and development conditions into alternatives and see them side by side. Overlapping land and the same heritage are counted once.",
    second: "Plans are saved only in this browser. Zones sent for analysis are not stored on the server.",
  },
  zoneLink: "Group zones into alternatives and compare",
  loading: "Opening your plans.",
  meta: {
    loading: "Loading the analysis information.",
    failed: "Could not load the analysis information.",
    retryName: "Try again: analysis information",
    kept: "The plans you saved are still in this browser.",
  },

  names: {
    alternative: (letter: string) => `Alternative ${letter}`,
    plan: (number: number) => `Plan ${number}`,
    version: (number: number) => `Version ${number}`,
  },

  plan: {
    none: "No plans yet. Choose zones you made on the map to create the first alternative.",
    noZones: "First, make a development zone on the map.",
    toMap: "Make zones on the map",
    select: "Plan",
    create: "New plan",
    name: "Plan name",
    memo: "Notes",
    memoNote: "Up to 1,000 characters.",
    nameRule: zoneEn.list.nameRule,
    export: "Export to file",
    exportFailed: "Could not create the file. Please try again.",
    import: "Import file",
    remove: "Delete plan",
    removeConfirm: (name: string) => `Delete the plan ‘${name}’? Its versions are deleted too.`,
    confirmRemove: "Delete",
    cancel: "Cancel",
    full: "You can keep up to 10 plans. Delete one, then try again.",
    saveFailed: "Could not save in this browser. Export the plan to a file.",
    empty: "This plan has no alternatives. Choose zones you made on the map to create one.",
    created: (name: string) => `Created the plan ‘${name}’.`,
    removed: (name: string) => `Deleted the plan ‘${name}’.`,
    imported: (name: string) => `Imported the plan ‘${name}’ from a file. Analyze the current alternatives again.`,
  },

  unreadable: {
    title: (count: number) => `${count} saved ${plural(count, "plan", "plans")} could not be read`,
    note: "The saved text could not be read, so it was not opened. It has been left as it is.",
    item: (order: number) => `Unreadable plan ${order}`,
    download: "Download as file",
    remove: "Delete",
    downloadName: (order: number) => `Download as file: unreadable plan ${order}`,
    removeName: (order: number) => `Delete: unreadable plan ${order}`,
    removeConfirm: (order: number) => `Delete unreadable plan ${order}? This cannot be undone.`,
  },

  importing: {
    tooBig: "The file is larger than 5 MB, so it was not imported.",
    readFailed: "Could not read the file. Choose it again.",
    notJson: "The file is not readable JSON, so it was not imported.",
    notPlan: "The file is not a CHIGIS comparison plan, so it was not imported.",
    newer: "The file uses a newer format, so it was not imported. Reload the page and try again.",
    badShape: "The file is not in the expected form, so it was not imported.",
    limits:
      "The file goes over a plan limit (6 alternatives, 10 zones, 20 versions, names of 50 characters, notes of 1,000 characters), so it was not imported.",
    full: "You already have 10 plans, so the file was not imported. Delete one, then try again.",
    version: (order: number) => `version ${order}`,
    alternative: (order: number) => `alternative ${order}`,
    zone: (order: number) => `zone ${order}`,
    where: (parts: string) => `Where: ${parts}`,
  },

  chooser: {
    legend: (max: number) => `Zones for the alternative (up to ${max})`,
    first: "Create the first alternative",
    create: "Create plan",
    add: "Create alternative",
    cancel: "Cancel",
    noneChosen: "Choose at least one zone.",
  },

  example: {
    intro:
      "New here? Try the example. It has three alternatives built from made-up zones that are not real plans. The values are calculated from the current analysis data.",
    open: "Open the example plan",
    opened: "Opened the example plan. Press ‘Analyze’ to calculate the values.",
    planName: "Example plan (made-up)",
    memo: "An example that is not a real development plan. The places and conditions of the zones are made up.",
    zone1: "Made-up zone 1",
    zone2: "Made-up zone 2",
    zone2Moved: "Made-up zone 2 (moved)",
    both: "Both zones",
    moved: "Zone 2 moved",
    onlyZone1: "Zone 1 only",
  },

  alternative: {
    add: "New alternative",
    full: "You can make up to 6 alternatives.",
    edit: "Edit",
    duplicate: "Duplicate",
    setBaseline: "Set as baseline",
    remove: "Delete",
    removeConfirm: (name: string) => `Delete ‘${name}’?`,
    confirmRemove: "Delete",
    cancel: "Cancel",
    buttonName: (action: string, name: string) => `${action}: ${name}`,
    show: (name: string) => `Show on map: ${name}`,
    added: (name: string) => `Created the alternative ‘${name}’.`,
    removed: (name: string) => `Deleted the alternative ‘${name}’.`,
  },

  status: {
    none: "Not analyzed yet",
    edited: "Changed since the last analysis",
    server: "The server's analysis has changed, so analyze it again",
    invalid: (what: string) => `Check the input: ${what}`,
    invalidBuffer: "surrounding distance",
  },

  analyze: {
    button: (count: number) => `Analyze (${count})`,
    progress: (index: number, total: number) => `Calculating alternative ${index} of ${total}.`,
    stop: "Stop",
    retry: "Try again",
    upToDate: "There is no alternative to analyze.",
    done: "The analysis is finished.",
    rejected: (count: number) =>
      `${alternativesOf(count)} could not be analyzed. Check the reason in the table.`,
    stopped: "The analysis was stopped.",
    halted: "The analysis was interrupted.",
    failedTitle: "Not analyzed",
    failedZone: (name: string) => `Zone: ${name}`,
  },

  versions: {
    title: "Versions",
    save: "Save the current state as a version",
    nameLabel: "Version name",
    view: "View",
    restore: "Restore",
    empty: "No versions saved.",
    withoutResult: (count: number) =>
      `${alternativesOf(count)} ${plural(count, "is", "are")} not up to date and will be saved without results. Save?`,
    confirmSave: "Save",
    cancel: "Cancel",
    viewing: (name: string) => `You are viewing the version ‘${name}’. It cannot be edited here.`,
    current: "Back to the current plan",
    restoreConfirm:
      "The current alternatives will be replaced with the ones in this version. To keep them, save them as a version first.",
    confirmRestore: "Restore",
    full: (name: string) => `Up to 20 versions are kept. Delete the oldest, ‘${name}’, and save?`,
    confirmFull: "Delete and save",
    fromFile: "Record from an imported file",
    savedAt: (when: string) => `Saved ${when}`,
    count: (count: number) => alternativesOf(count),
    saved: (name: string) => `Saved the version ‘${name}’.`,
    restored: (name: string) => `Restored the alternatives of the version ‘${name}’.`,
    analyzed: (id: string, when: string) => `Analysis ${id} · ${when}`,
  },

  table: {
    label: "Alternative comparison table",
    item: "Item",
    noValue: "No value",
    baseline: "Baseline",
    same: "Same as the baseline",
    diffNote: (name: string) =>
      `Small text shows the difference from the baseline, ‘${name}’. A larger or smaller value does not mean a better alternative.`,
    footnote:
      "The numbers are only placed side by side. This does not mean that any alternative is better. Low risk does not mean that there are no archaeological sites. Environment, cost, traffic and public benefit are not covered.",
    pick: "Alternative to view",
    sources: "Data sources",
  },

  groups: {
    size: "Size and conditions",
    risk: "Risk",
    confidence: "Data confidence",
    uncertainty: "Prediction uncertainty",
    heritage: "Heritage",
    impact: "Development impact",
    checks: "Things to check",
    opinion: "Opinion",
    warnings: "Warnings",
  },

  rows: {
    zones: result.zoneHeading,
    developmentType: rows.developmentType,
    buffer: rows.buffer,
    area: "Combined area",
    sumOverlap: "Sum of zone areas and overlap",
    analyzedShare: rows.analyzedShare,
    classes: rows.classes,
    highShare: rows.highShare,
    highArea: rows.highArea,
    mean: rows.mean,
    max: rows.max,
    zoneHighShare: "Share rated ‘High’ or above, by zone",
    typeRisk: rows.typeRisk,
    lowest: rows.lowest,
    highest: rows.highest,
    overlaps: rows.overlaps,
    nearby: rows.nearby,
    nearest: rows.nearest,
    excavation: rows.excavation,
    volume: result.volumeRow,
    overlapRange: rows.overlapRange,
    opinion: "Opinion for the zone that needs the most care",
    warnings: "Points to note",
  },

  values: {
    named: (name: string, value: string) => `${name}: ${value}`,
    spaced: (name: string, value: string) => `${name} ${value}`,
    notChosen: "Not chosen",
    sum: (area: string) => `Sum ${area}`,
    overlap: (area: string) => `Overlap ${area}`,
    zonesAssumed: (count: number) =>
      `${zonesOf(count)} with no excavation area ${plural(count, "was", "were")} counted as all land`,
    noDepth: "Depth not entered",
    zonesWithoutDepth: (count: number) => `${zonesOf(count)} without depth left out`,
    nearbyCount: compareEn.values.nearbyCount,
    meanMax: compareEn.values.meanMax,
    withKind: compareEn.values.withKind,
    count: compareEn.values.count,
    none: result.none,
    zones: (names: string) => `Zones: ${names}`,
    points: (value: string) => `${value} pts`,
    percentPoints: (value: string) => `${value} pp`,
    counts: (value: string) => value,
    shareLabel: compareEn.shareLabel,
  },

  notices: {
    area: "The areas of the alternatives differ greatly, so shares alone are hard to compare. Look at them together with the areas.",
    buffer: "The surrounding distances differ, so the surroundings values are hard to compare side by side.",
  },

  edit: {
    title: (name: string) => `Edit ${name}`,
    close: messagesEn.panel.close,
    name: "Alternative name",
    zones: "Zones",
    zoneName: "Zone name",
    removeZone: "Remove",
    removeZoneName: (name: string) => `Remove: ${name}`,
    lastZone: "An alternative needs at least one zone, so the last zone cannot be removed.",
    addHeading: "Add zones from the map",
    addButton: "Add chosen zones",
    noMapZones: "There are no zones on the map.",
    zonesFull: "An alternative holds up to 10 zones.",
    applyHeading: "Apply the same conditions to all zones",
    applyNote: "Only the filled fields are applied to all zones. Empty fields are left as they are.",
    apply: "Apply to all zones",
    applied: (count: number) => `Applied to ${zonesOf(count)}.`,
    nothingToApply: "Fill in a field to apply.",
  },

  map: {
    picker: "Alternative on the map",
    description:
      "A map of the alternatives' zones over the risk layer. Thick lines are the chosen alternative and thin gray lines are the other alternatives' zones. While the map has focus, use the arrow keys to move and the plus and minus keys to zoom.",
    loading: "Loading the map.",
    keptReadable: "The tables and text can still be read.",
    basemap: {
      text: "Cannot reach the basemap server, so a plain background is shown. Everything else still works.",
      retry: "Try again",
      retrying: "Checking",
      retryFailed: "Tried again, but it is still not reachable.",
    },
    legendRisk: "Risk",
    selected: "Zones of the chosen alternative",
    others: "Zones of other alternatives",
  },

  levels: ["Very low", "Low", "Moderate", "High", "Very high"],

  types: {
    tomb: "Tombs",
    buddhist: "Buddhist heritage",
    fortress: "Fortresses and government offices",
    living: "Settlement, production and other",
  },

  checks: {
    area_threshold: "Area threshold for impact diagnosis",
    designated_overlap: "Overlap with designated areas and protection zones",
    preservation_area: "Historic and cultural environment preservation area",
    buried_heritage_area: "Areas with recorded buried heritage and areas designated by public notice",
  },

  opinions: {
    consult_first: "We suggest consulting the responsible authority first, before finalizing the plan.",
    onsite_review_first: "At the planning stage, consider an on-site check by experts first.",
    onsite_review_with_layout: "When reviewing the layout, consider an on-site check as well.",
    no_strong_signal: "The current data shows no notable signal. This does not mean there is no heritage.",
  },

  warnings: {
    single: {
      zone_smaller_than_cell:
        "The zone is smaller than one cell (10,000 m²), so the results are rough. The cell size is a unit of calculation and does not mean positional accuracy.",
      zone_partly_water: (area: string) =>
        `The zone has ${area} m² of water that was not analyzed. This area is left out of the analysis. It only means that it was not analyzed because it is water, not that there is no heritage.`,
      zone_partly_outside: (area: string, share: string) =>
        `${area} m² (${share}) of the zone is outside the analysis area (Gyeongju), so only the part inside was analyzed.`,
      far_from_known_sites:
        "There is no designated heritage within 3 km of the zone. Risk also reflects the distance to known heritage sites, so it can be low in places like this. This does not mean there is no heritage. Check environmental similarity as well.",
    },
    several: {
      zone_smaller_than_cell:
        "The combined area of the alternative's zones is smaller than one cell (10,000 m²), so the results are rough. The cell size is a unit of calculation and does not mean positional accuracy.",
      zone_partly_water: (area: string) =>
        `The alternative's zones have ${area} m² of water that was not analyzed. This area is left out of the analysis. It only means that it was not analyzed because it is water, not that there is no heritage.`,
      zone_partly_outside: (area: string, share: string) =>
        `${area} m² (${share}) of the alternative's zones is outside the analysis area (Gyeongju), so only the part inside was analyzed.`,
      far_from_known_sites:
        "There is no designated heritage within 3 km of the alternative's zones. Risk also reflects the distance to known heritage sites, so it can be low in places like this. This does not mean there is no heritage. Check environmental similarity as well.",
    },
    overlap: (area: string) =>
      `The zones overlap each other by ${area} m². The combined area counts it only once, but the expected excavation area and volume may count it twice.`,
    depthMissing: (count: number) =>
      `${zonesOf(count)} without an excavation depth ${plural(count, "is", "are")} left out of the excavation volume.`,
    outsideShare: (percent: string) => `${percent}%`,
    almostAll: "more than 99.9%",
  },
};
