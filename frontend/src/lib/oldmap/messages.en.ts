/** "Land use read from the 1936 map" 화면의 영어 문구. */
import type { Shape } from "@/lib/i18n/localized";
import type { oldmapKo } from "./messages.ko";

const cellsWord = (count: string): string => (count === "1" ? "cell" : "cells");

export const oldmapEn: Shape<typeof oldmapKo> = {
  title: "Land use read from the 1936 map",
  documentTitle: "Land use read from the 1936 map · CHIGIS",
  link: "Land use read from the 1936 map",
  back: "Back to the map",
  guide:
    "AI read the symbols on the 1:50,000 map revised in 1936–1937, gave each 100 m cell a land use, and compared it with today. It is not used in the risk index.",
  loading: "Loading.",
  failed: "Could not load the old map reading.",
  retryName: "Try loading the old map reading again",
  notMade: {
    before: "The old map has not been read yet. Run ",
    command: "python -m chigis.oldmap",
    after: " on the server to see it.",
  },

  map: {
    description:
      "When the map has focus, use the arrow keys to move and the plus and minus keys to zoom. Press Enter to show the cell at the map center under 'Selected cell'.",
    loading: "Loading the map.",
    keptReadable: "You can still read the tables and text in the panel.",
    basemap: {
      text: "Cannot reach the basemap server, so a plain background is shown. Everything else still works.",
      retry: "Try again",
      retrying: "Checking",
      retryFailed: "Tried again, but still not connected.",
    },
  },

  view: {
    heading: "View",
    mode: "Map to show",
    old: "Old land use",
    now: "Present land",
    change: "Change",
    show: "Show on the map",
    picture: "Old map image",
    opacity: "Opacity",
    opacityName: "Old map image opacity",
    opacityValue: (percent: number) => `${percent}%`,
    pictureCovers: "With the image on, cell colors look different from the legend.",
    pictureApart: "The image and the cells may look tens of meters apart.",
    noPicture: "The server has not made an old map image, so none is shown. Everything else still works.",
    pictureFailed: "Could not load information about the old map image. Everything else still works.",
    pictureRetryName: "Try loading the old map image information again",
    retry: "Try again",
    symbols: "Symbol points (from zoom 12)",
    symbolsTooFar: "Symbol points are not visible this far out. Zoom in further.",
  },

  tiles: {
    land: "Could not load part of the land use map.",
    landRetryName: "Load the land use map again",
    symbols: "Could not load some symbol points.",
    symbolsRetryName: "Load the symbol points again",
    picture: "Could not load part of the old map image.",
    pictureRetryName: "Load the old map image again",
    retry: "Reload",
  },

  legend: {
    heading: "Legend",
    cells: (count: string) => `${count} ${cellsWord(count)}`,
    original: "Map legend",
    fewTests: "Too few test cells to judge",
    hatch: "White stripes: cells with low certainty",
    countsNote: "Cell counts are what the map shows, not citywide shares.",
    nowNote: "Present land is the cover that takes up most of each cell in ESA WorldCover 2021.",
    changeNote: "Change is shown only for cells with high certainty.",
    symbols: "Symbol points (places AI found on the map)",
    found: (count: string) => `${count} found`,
  },

  city: {
    heading: "Whole city",
    intro: (cells: string) => `Measured with ${cells} random ${cellsWord(cells)} that AI read.`,
    basis: (read: string) =>
      `Shares are out of the ${read} ${cellsWord(read)} among them that could be classed. Brackets and lines show the 90% range.`,
    ambiguous: (count: string) => `${count} ${cellsWord(count)} could be read in more than one way.`,
    oldCaption: "Share of each old land use",
    use: "Old land use",
    share: "Share (90% range)",
    became: "What the old land is today",
    becameNote: "Shares are given only for old land uses with 30 or more cells. For the rest, only cell counts are given.",
    becameCaption: (name: string, cells: string) => `Old land use ${name}: ${cells} ${cellsWord(cells)}`,
    nowUse: "Present land",
  },

  test: {
    heading: "How well it matches",
    summary: (cells: string, matched: string, share: string, range: string) =>
      `In ${matched} of ${cells} test ${cellsWord(cells)} (${share}, 90% range ${range}), the map matched what AI read from the image alone.`,
    unread: (total: string, unread: string) =>
      `${unread} of ${total} test ${cellsWord(total)} could not be read and were left out.`,
    sure: (cells: string, matched: string, share: string, range: string) =>
      `Counting only the ${cells} ${cellsWord(cells)} with a sure label: ${matched} (${share}, 90% range ${range}).`,
    baselines: "Baselines (all cells read)",
    method: "Method",
    same: "Matching share (90% range)",
    thisMethod: "The map on this page",
    terrainOnly: "Classifier using terrain only",
    mostCommon: "Always answering the most common class",
    levels: "Three levels of certainty",
    level: "Certainty",
    matched: "Matching",
    total: "Test cells",
    matrix: "Confusion table",
    matrixCaption: "Rows are the labels AI read; columns are the classes shown on the map.",
    matrixCorner: "Label / Map",
    symbols: "Results by symbol",
    symbolsNote:
      "'Correct' is the share of found symbols that match a label. 'Found' is the share of labeled symbols that were found. Brackets show the 90% range.",
    symbol: "Symbol",
    labels: "Labels",
    precision: "Correct",
    recall: "Found",
    dots: "Points on map",
    dotsShown: "Shown",
    dotsHidden: "Hidden",
    tooFew: "Too few labels to judge",
  },

  spot: {
    heading: "Selected cell",
    hint: "Click a cell on the map to see its values.",
    center: "Show the cell at map center",
    nothing: "There is no cell read from the old map here.",
    waiting: "The land use map is still loading. Click again in a moment.",
    unavailable: "The land use map could not be loaded, so the values here are unknown.",
    old: "Old land use",
    level: "Certainty",
    now: "Present land",
    change: "Change",
    noChange: "Change is not judged because certainty is not high.",
    outlined: "The 100 m cell outlined on the map.",
  },

  about: {
    heading: "Please note and sources",
    notes: "Please note",
    labels: "Labels",
    unreviewed: "Read by AI. Experts have not checked them.",
    reviewed: "Read by AI and checked by experts.",
    labelCounts: (train: string, test: string, windows: string, random: string) =>
      `${train} training cells, ${test} test cells, ${windows} test windows, ${random} random cells`,
    model: "Model",
    modelValue: (name: string, parameters: string) => `${name} (${parameters} weights)`,
    source: "Data sources",
    license: "Terms of use",
  },
};
