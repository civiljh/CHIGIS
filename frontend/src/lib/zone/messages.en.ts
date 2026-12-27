/**
 * 개발 구역 화면의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다.
 * 뜻과 세기는 한국어를 그대로 옮긴다. 한계와 주의 문장은 줄이거나 부드럽게 하지 않는다.
 */
import type { Shape } from "@/lib/i18n/localized";
import type { checkStatusKo, dataStatusKo, developmentTypeKo, exportFileKo, zoneKindKo, zoneKo } from "./messages.ko";
import { plural } from "./plural";

const zones = (count: number) => `${count} ${plural(count, "zone", "zones")}`;

export const zoneEn: Shape<typeof zoneKo> = {
  panel: {
    title: "Zones",
    busy: "You are drawing or editing on the map. You can use this after you finish or cancel.",
  },

  list: {
    heading: "Your zones",
    storageNote: "Saved only in this browser, not on the server.",
    empty: "No zones yet. Make one by entering coordinates or by importing a file.",
    emptyWithDrawing: "No zones yet. Make one by drawing on the map, entering coordinates or importing a file.",
    count: (count: number, max: number) => `Zones ${count}/${max}`,
    full: (max: number) => `You can make up to ${max} zones. Delete one before making another.`,
    defaultName: (number: number) => `Zone ${number}`,
    rename: "Rename",
    renameLabel: "Zone name",
    save: "Save",
    cancel: "Cancel",
    nameRule: "Enter a name of 1–50 characters.",
    show: "Show on map",
    remove: "Delete",
    confirmRemove: "Delete this zone? This cannot be undone.",
    confirmYes: "Delete zone",
    lost: "Some saved items could not be read and were discarded.",
    saveFailed: "Could not save in this browser. Your zones may be lost if you reload.",
  },

  shape: {
    heading: "Selected zone",
    screenValue: "Calculated on screen",
    analysisValue: "Analysis result",
    area: "Area",
    perimeter: "Perimeter",
    edit: "Edit shape",
    holes: "The shape of a zone with holes cannot be edited on the map.",
  },

  importing: {
    title: "Import from file",
    hint: "Adds the polygons in a GeoJSON file as zones. Export the file from QGIS or a similar tool in longitude and latitude (EPSG:4326). The file is read only in this browser. Analysis results are not imported, so analyze the zones after adding them.",
    choose: "Choose file",
    reading: "Reading the file.",
    found: (total: number) => `Found ${total} ${plural(total, "polygon", "polygons")} in the file.`,
    truncated: (shown: number) => `Only the first ${shown} are shown.`,
    skippedPoints: (count: number) => `${count} ${plural(count, "point", "points")}`,
    skippedLines: (count: number) => `${count} ${plural(count, "line", "lines")}`,
    skippedOthers: (count: number) => `${count} other ${plural(count, "item", "items")}`,
    skipped: (list: string) => `Skipped because they are not polygons: ${list}`,
    room: (room: number, selected: number) => `Places left: ${room} · Selected: ${selected}`,
    noRoom: "No places left. Delete a zone before adding.",
    noneUsable: "There are no polygons that can be added.",
    listLabel: "Polygons to import",
    unnamed: (order: number) => `No name (polygon ${order} in the file; named automatically when added)`,
    approxArea: (area: string) => `Approximate area ${area}`,
    usable: "Can be added.",
    unusable: (reason: string) => `Cannot be added. ${reason}`,
    conditionsKept: "Development conditions are imported too.",
    conditionsDropped: "The development conditions are not valid, so only the shape and name are imported.",
    add: "Add selected zones",
    cancel: "Cancel",
    added: (count: number) => `Added ${zones(count)}.`,
    problems: {
      badPoints: "There are too few points, or some are not numbers.",
      notClosed: "The outline is not closed (the first and last points differ).",
      tooManyVertices: "There are more than 2,000 vertices (including holes).",
      crossing: "The outline crosses itself.",
      outside: "It is outside Gyeongju.",
      tooSmall: "The area is smaller than 100 m².",
      tooLarge: "The area is larger than 100 km².",
    },
    errors: {
      wrongType: "Only GeoJSON files (.geojson, .json) are read. In QGIS, export in GeoJSON format.",
      tooBig: "The file is larger than 5 MB and was not read.",
      unreadable: "Could not read the file. Choose it again.",
      empty: "The file is empty.",
      encoding:
        "The file has characters that are not UTF-8, so it was not read. In QGIS, choose UTF-8 encoding and export again.",
      notReadable: "Could not read the contents of the file. It may be damaged or not in GeoJSON format.",
      notGeoJson: "This is not a GeoJSON file. In QGIS, export again in GeoJSON format with EPSG:4326.",
      crs: (name: string) => `Files in the ${name} coordinate system are not read. In QGIS, export with EPSG:4326.`,
      unknownCrs: "Files with an unknown coordinate system are not read. In QGIS, export with EPSG:4326.",
      notLonLat: "The coordinates do not look like longitude and latitude. In QGIS, export with EPSG:4326.",
      swapped:
        "Longitude and latitude seem to be swapped. Choose a file fixed so that the first value is the longitude and the second is the latitude.",
      noPolygon: "The file has no polygons that can be read.",
      noGeometry: "The file has no geometry.",
    },
  },

  exporting: {
    one: "Export this zone",
    all: "Export all zones",
    noResult: "Only the shape and conditions are exported, without analysis results.",
    someWithoutResult: (count: number) =>
      `For ${zones(count)} without analysis results, only the shape and conditions are exported.`,
    done: (count: number) => `Exported ${zones(count)} to a GeoJSON file.`,
    blanked: "Conditions with invalid input were left empty.",
    failed: "Could not make the file. Try again.",
  },

  drawing: {
    heading: "New zone",
    polygon: "Draw polygon",
    circle: "Draw circle",
    freehand: "Draw freehand",
    bar: "Drawing guide",
    hints: {
      polygon:
        "Click the map to place vertices. After placing at least 3, click the first or last point again, or press ‘Finish drawing’.",
      circle: "Drag outward from the center of the circle. Release to finish.",
      freehand: "Press and drag along the outline of the zone. Release to finish.",
      edit: "Drag vertices to move them, and click the small dots in the middle of edges to add vertices. Drag inside the zone to move it as a whole. Delete a vertex with the right mouse button, or turn on ‘Delete vertex’ and click it.",
      delete: "Click the vertex to delete. At least 3 vertices must remain.",
    },
    finish: "Finish drawing",
    save: "Finish editing",
    cancel: "Cancel",
    deleteVertex: "Delete vertex",
    dismiss: "Close",
    notices: {
      created: (name: string) => `New zone created: ${name}. Enter development conditions and analyze it.`,
      saved: "Saved the edited shape.",
      unchanged: "The shape did not change.",
      drawCancelled: "Drawing canceled.",
      editCancelled: "Editing canceled. The shape did not change.",
      basemapChanged: "The basemap changed, so the shape you were drawing was cleared. Draw it again.",
      screenChanged: "Leaving the map cleared the shape you were drawing. Draw it again.",
      unavailable: "Could not start drawing on the map. Reload and try again.",
      needThreePoints: "Place at least 3 vertices first.",
      keepThree: "At least 3 vertices must remain.",
      deleteCrosses: "That vertex cannot be deleted, because the lines would cross.",
    },
    problems: {
      crossing: "No zone was made, because lines cross or touch. Draw it again without overlaps.",
      tooSmall: "The zone is too small. Draw it again with at least 100 m².",
      tooLarge: "The zone is too large (maximum 100 km²). Zoom in and draw it again.",
      tooManyVertices: "There are too many vertices. Draw it again with 2,000 or fewer.",
    },
    editProblems: {
      crossing: "Cannot save, because lines cross or touch. Move a vertex or press ‘Cancel’.",
      tooSmall: "Cannot save, because the zone is smaller than 100 m².",
      tooLarge: "Cannot save, because the zone is larger than 100 km².",
      tooManyVertices: "Cannot save, because there are more than 2,000 vertices.",
    },
  },

  coordinates: {
    title: "Make from address or coordinates",
    hint: "Enter an address or center coordinates and a size to make a rectangular zone.",
    lon: "Center longitude",
    lat: "Center latitude",
    width: "Width (east–west, m)",
    height: "Height (north–south, m)",
    fill: "Fill with the map center",
    noCenter: "The map center is not available. Press again in a moment.",
    create: "Make rectangle",
    lonRequired: "Enter the center longitude.",
    latRequired: "Enter the center latitude.",
    widthRequired: "Enter the width.",
    heightRequired: "Enter the height.",
    notNumber: "Enter a number.",
    lonRange: (west: string, east: string) => `Enter a longitude within Gyeongju (${west}–${east}).`,
    latRange: (south: string, north: string) => `Enter a latitude within Gyeongju (${south}–${north}).`,
    sideRange: "Enter a value from 1 to 20,000 m.",
    areaRange: "Width × height must be from 100 m² to 100 km².",
    created: "Made a rectangular zone.",
  },

  conditions: {
    heading: "Development conditions",
    type: "Development type",
    typePlaceholder: "Select",
    buildingArea: "Building footprint (m²)",
    infrastructureArea: "Road and infrastructure area (m²)",
    areaAssumption:
      "If both the building footprint and the road and infrastructure area are empty, we assume that all the land analyzed in the zone is excavated. If either is filled in, the sum of the entered values is used. Entering 0 means there is no excavation.",
    floorsAbove: "Floors above ground",
    floorsBelow: "Floors below ground",
    floorsNote: "Floor counts are not used in the calculation. They appear only in the report.",
    depth: "Excavation depth (m)",
    depthNote: "If left empty, the excavation volume is not calculated.",
    buffer: "Surrounding distance (m)",
    bufferNote: "100–1,000 m. If left empty, 500 m is used.",
    typeRequired: "Select a development type.",
    notNumber: "Enter a number. Example: 12,000",
    areaRange: "Enter a value from 0 to 100,000,000 m².",
    floorsRange: "Enter a whole number from 0 to 200.",
    depthRange: "Enter a value from 0 to 1,000 m.",
    bufferRange: "Enter a whole number from 100 to 1,000 m.",
    analyze: "Analyze",
    analyzing: "Analyzing",
    analyzingNote: "Analyzing. Pressing again sends a new request.",
  },

  failure: {
    retry: "Try again",
    unknown: "Could not process the analysis result. Try again.",
  },

  result: {
    region: "Analysis result",
    ready: "The analysis result is ready.",
    stale: "The zone or conditions have changed. Analyze again.",
    previousTag: "Previous result",
    recommendationTitle: "Survey priority opinion",
    partialTitle: "Result for the analyzed part",
    underTenthPercent: "less than 0.1%",
    analyzedSentence: (percent: string) => `Analyzed ${percent} of the drawn zone.`,
    notLegal: "This is a reference opinion, not a legal judgment.",

    zoneHeading: "Zone",
    areaRow: "Area",
    perimeterRow: "Perimeter",
    analyzedRow: "Analyzed area",
    waterRow: "Water (not analyzed)",
    outsideRow: "Outside Gyeongju",
    none: "None",

    riskHeading: "Risk",
    riskBar: "Area by risk level inside the zone",
    tableCaption: "Area by risk level (inside the zone)",
    levelColumn: "Level",
    areaColumn: "Area",
    percentColumn: "Share",
    mean: "Mean",
    highest: "Highest",
    lowestValue: "Lowest value",
    highestValue: "Highest value",
    openMaxCell: "View the highest-scoring cell",
    environment: "Environmental similarity (terrain only)",

    confidenceHeading: "Data confidence",
    confidenceHint: "The higher the value, the more complete the supporting data.",
    confidenceBar: "Area by confidence level inside the zone",
    uncertaintyHeading: "Prediction uncertainty",
    uncertaintyHint: "The higher the value, the more easily the score can change.",
    uncertaintyBar: "Area by uncertainty level inside the zone",

    surroundingsHeading: (distance: string) => `Compared with the surrounding ${distance}`,
    inside: "Inside the zone",
    around: (distance: string) => `Surrounding ${distance}`,
    aroundArea: "Analyzed area around the zone",
    noSurroundingLand: "There is no land to analyze around the zone.",
    itemColumn: "Item",
    riskMean: "Mean risk",
    riskMax: "Highest risk",
    environmentMean: "Mean environmental similarity",
    confidenceMean: "Mean confidence",
    confidenceMin: "Lowest confidence",
    uncertaintyMean: "Mean uncertainty",
    uncertaintyMax: "Highest uncertainty",
    riskPairBar: (where: string) => `Risk: ${where}`,
    confidencePairBar: (where: string) => `Confidence: ${where}`,
    uncertaintyPairBar: (where: string) => `Uncertainty: ${where}`,

    typesHeading: "Results by type",
    typesCaption: "Risk by type (inside the zone)",
    typeColumn: "Type",

    heritageHeading: "Designated heritage",
    overlapsHeading: "Overlapping designated areas and protection zones",
    noOverlaps: "No designated areas or protection zones overlap.",
    overlapArea: "Overlapping area",
    nearbyHeading: (distance: string) => `Within ${distance}`,
    noNearby: (distance: string) => `There are no other designated areas or protection zones within ${distance}.`,
    nearestHeading: "Nearest",
    noNearestData: "Unknown, because there is no data on designated areas and protection zones.",
    touching: "Overlaps the zone",
    noEra: "No era data",
    heritageNote:
      "Distances are measured from the zone to the combined shape of the designated area and protection zone. Sites that are not designated are not in this list.",

    impactHeading: "Effects of the development conditions",
    impactNote: "An assumption-based calculation that compares only the entered conditions with the area of the shape.",
    developmentRow: "Development type",
    excavationRow: "Expected excavation area",
    excavationAssumed: "Assumes that all analyzed land is excavated",
    volumeRow: "Expected excavation volume",
    volumeValue: (value: string) => `${value} m³`,
    highAreaRow: "Area rated ‘High’ or above",
    overlapRangeRow: "Possible overlap with excavation",
    noHighArea: "There is no area rated ‘High’ or above.",
    avoidable: "The area rated ‘High’ or above can be avoided by adjusting the layout (area comparison only).",
    unavoidable: "It is difficult to avoid all of the area rated ‘High’ or above (area comparison only).",

    checksHeading: "Things to check",
    lawCheckedOn: (date: string) => `Law checked on ${date}`,

    limitsHeading: "Limitations and sources",
    sourcesHeading: "Data used",
    sourcesUnavailable:
      "Could not load the data names and attributions. You can find them under ‘Data sources’ in the ‘Info’ panel.",
    unknownSource: "Data with an unknown name",
    retrievedOn: (date: string) => `Retrieved ${date}`,
    retrievedUnknown: "No retrieval record",
    dataStatusRow: "Analysis data status",
    analysisIdRow: "Analysis ID",
    analyzedAtRow: "Analyzed at",
  },
};

export const exportFileEn: Shape<typeof exportFileKo> = {
  notice: "Reference material with no legal effect. The scores are not the probability that heritage will be found.",
};

export const developmentTypeEn: Shape<typeof developmentTypeKo> = {
  housing: "Housing",
  commercial: "Commercial",
  industrial: "Industrial",
  road: "Road",
  public: "Public",
  energy: "Energy",
  other: "Other",
};

export const checkStatusEn: Shape<typeof checkStatusKo> = {
  may_apply: "May apply",
  not_indicated: "Does not apply based on current data",
  unknown: "Needs checking",
};

export const zoneKindEn: Shape<typeof zoneKindKo> = {
  designated: "Designated area",
  protection: "Protection zone",
};

/** A의 사전(`messagesKo.analysis.dataStatus`)의 영어와 한 글자도 다르지 않아야 한다(지시서가 정한 말). */
export const dataStatusEn: Shape<typeof dataStatusKo> = {
  real: "Calculated from real data",
  experimental: "Experimental result",
  simulated: "Simulated data",
  unknown: "Data status not confirmed",
};
