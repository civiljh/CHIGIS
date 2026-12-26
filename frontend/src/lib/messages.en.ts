/** 화면 공통 문구의 영어. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다(ADR-0014). 낱말은 작업의 낱말표를 따른다. */
import type { Shape } from "@/lib/i18n/localized";
import type { messagesKo } from "./messages.ko";

/** 음수는 U+2212로 적는다. 받는 글자는 자릿점까지 찍은 수다. */
const minus = (value: string): string => value.replace(/^-/, "−");
const twoDigits = (value: string): string => value.padStart(2, "0");

export const messagesEn: Shape<typeof messagesKo> = {
  app: {
    name: "CHIGIS",
    tagline: "Gyeongju preliminary heritage review",
    documentTitle: "CHIGIS · Gyeongju preliminary heritage review",
    documentDescription:
      "A map tool that helps you judge heritage survey priority when reviewing development projects in Gyeongju.",
  },

  language: {
    announce: "Language: English",
  },
  toolbar: {
    label: "Toolbar",
    layers: "Layers",
    fitAll: "Full extent",
    info: "Info",
  },

  panel: {
    close: "Close",
  },

  layers: {
    title: "Layers",
    basemapLegend: "Basemap",
    basemapStandard: "Standard map",
    basemapStandardHint: "Map with roads, place names and terrain",
    basemapNone: "No basemap",
    basemapNoneHint: "Plain background",
  },

  analysis: {
    legend: "Analysis results",
    options: {
      risk: "Overall risk",
      type: "Risk by type",
      environment: "Environmental similarity only",
      confidence: "Data confidence",
      uncertainty: "Prediction uncertainty",
      none: "Do not show",
    },
    typeLabel: "Heritage type",
    descriptions: {
      risk: "How strong the heritage-related signal is, ranked within Gyeongju. It is not a probability of finding a site.",
      type: "How strong the signal is for the chosen type only, ranked within Gyeongju. It is not a probability of finding a site.",
      environment:
        "A rank based only on the terrain conditions in the risk. It does not use the distance to known heritage sites, so check it as well when you look at places far from known heritage sites.",
      confidence: "The quality of the input data used at the location. The higher it is, the stronger the evidence.",
      uncertainty:
        "How much the rank moves when calculation assumptions are changed. The higher it is, the more carefully you should read it.",
      none: "Analysis results are not colored on the map. You can still select cells.",
    },
    environmentName: "Environmental similarity",
    typeViewName: (type: string) => `Risk (${type})`,
    smallSample: "Calculated from distance only because the sample is small.",
    scaleLabel: "Color scale",
    scaleClasses: "5 classes",
    scaleContinuous: "Continuous",
    opacity: "Opacity",
    opacityValue: (percent: number) => `${percent}%`,
    legendOf: (name: string) => `${name} legend`,
    topShare: (percent: number) => `Top ${percent}%`,
    notAnalyzed: "Not analyzed (water)",
    zoomHint: "Cells are not visible at this scale. Zoom in.",
    loading: "Loading the analysis information.",
    loadFailed: "Could not load the analysis information.",
    retry: "Try again",
    retryName: "Try again: analysis information",
    tileError: "Some map data could not be loaded.",
    patternError:
      "The dot and hatch patterns could not be drawn on the map. Color alone makes it hard to tell prediction uncertainty and data confidence apart. Reload the page.",
    tileRetry: "Try again",
    dataStatus: {
      real: "Calculated from real data",
      experimental: "Experimental result",
      simulated: "Simulated data",
      unknown: "Data status not confirmed",
    },
  },

  references: {
    heritageLegend: "Cultural heritage",
    designated: "Designated area",
    protection: "Protection zone",
    baseLegend: "Terrain and boundary",
    waterways: "Rivers",
    boundary: "Gyeongju boundary",
  },

  cell: {
    title: "Selected cell",
    clear: "Clear selection",
    announce: (items: string[]) => `Selected cell: ${items.join(", ")}`,
    typeHeading: "Highest-scoring type",
    nearestNone: "There is no designated area or protection zone data.",
    distance: (distance: string) => `${distance} away`,
    environmentIn: (score: string, label: string) => `Environmental similarity ${score} ${label}`,
    loading: "Loading the cell information.",
    loadFailed: "Could not load the cell information.",
    retry: "Try again",
    id: "Cell ID",
    center: "Center",
    coordinates: (lat: string, lon: string) => `Latitude ${lat} · Longitude ${lon}`,
    overlaps: "Overlaps a designated area or protection zone",
    zones: { designated: "Designated area", protection: "Protection zone" },
    nearest: "Nearest heritage site",
    dominantType: "Highest-scoring type",
    meanings: {
      risk: "A relative rank within Gyeongju. It is not a probability of finding a site.",
      confidence: "The quality of the input data. The higher it is, the stronger the evidence.",
      uncertainty:
        "How much the score moves when calculation conditions are changed. The higher it is, the more carefully you should read it.",
    },
    scoreOf: (name: string, score: string, label: string) => `${name} ${score} ${label}`,
    environmentOnly: (score: string, label: string) => `Environmental similarity alone: ${score} ${label}`,
    gridNote: "The 100 m cell is a calculation unit, not location accuracy.",
  },

  map: {
    label: "Map of Gyeongju",
    description:
      "When the map has focus, move it with the arrow keys and zoom with the plus and minus keys or the mouse wheel. Press Enter to select the cell at the center of the screen, and press Esc to clear the selection.",
    zoomIn: "Zoom in",
    zoomOut: "Zoom out",
    fitStudyArea: "Show all of Gyeongju",
    attributionToggle: "Toggle attribution",
    attributionFeedback: "Map feedback",
    logo: "MapLibre logo",
    marker: "Map marker",
    popupClose: "Close",
    fullscreenEnter: "Enter full screen",
    fullscreenExit: "Exit full screen",
    geolocate: "Find my location",
    geolocateUnavailable: "Location not available",
    resetBearing: "Reset the map to north up",
    globeEnable: "View as a globe",
    globeDisable: "View as a flat map",
    terrainEnable: "Show 3D terrain",
    terrainDisable: "Turn off 3D terrain",
    gestureWindows: "Hold Ctrl and scroll to zoom",
    gestureMac: "Hold ⌘ and scroll to zoom",
    gestureMobile: "Use two fingers to move the map",
    unitMeters: "m",
    unitKilometers: "km",
    unitFeet: "ft",
    unitMiles: "mi",
    unitNauticalMiles: "nmi",
    loading: "Loading the basemap",
    fatal: "The map cannot be shown. Check your browser's graphics acceleration (WebGL) setting, then reload the page.",
    loadFailed: "The map components could not be loaded. Check the server connection, then reload the page.",
    heritageAttribution: "Korea Heritage Service",
  },

  basemapNotice: {
    text: "Cannot connect to the basemap server, so a plain background is shown. The analysis features still work.",
    retry: "Try again",
    retrying: "Checking",
    retryFailed: "Tried again, but still cannot connect.",
  },

  format: {
    noData: "No data",
    underOneSquareMeter: "Under 1 m²",
    squareMeters: (value: string) => `${minus(value)} m²`,
    squareKilometers: (value: string) => `${minus(value)} km²`,
    meters: (value: string) => `${minus(value)} m`,
    kilometers: (value: string) => `${minus(value)} km`,
    date: (year: string, month: string, day: string) => `${year}-${twoDigits(month)}-${twoDigits(day)}`,
    dateTime: (date: string, hour: string, minute: string) => `${date} ${hour}:${minute}`,
    below: (limit: number) => `Under ${limit}`,
    atLeast: (limit: number) => `${limit} or more`,
  },

  status: {
    label: "Status bar",
    pointerLabel: "Cursor",
    centerLabel: "Center",
    lng: "Lon",
    lat: "Lat",
    analysisId: (id: string, date: string) => `Analysis ${id} · ${date}`,
    hover: (name: string, value: number, label: string) => `${name} ${value} ${label}`,
    scaleLabel: "Scale",
    crs: "Display EPSG:3857 · Analysis EPSG:5179",
    server: {
      checking: "Checking server",
      unreachable: "Server not connected",
      noData: "No analysis data",
      ready: "Analysis data ready",
      recheck: "Check again",
    },
  },

  info: {
    title: "Info",
    purpose: {
      heading: "What CHIGIS does",
      body: [
        "A map that helps you judge where to look for buried cultural heritage first when reviewing development projects in Gyeongju.",
        "It shows the risk at each location and the evidence behind it, as reference material for setting survey priority.",
      ],
    },
    limits: {
      items: [
        "It does not determine where archaeological sites are.",
        "It does not make permit, preservation or legal decisions. The responsible authorities and experts make the final decision.",
        "Risk is a relative index compared within Gyeongju. It is not a probability of finding a site or a measure of accuracy.",
        "A low score does not mean there is no site. The place may not have been surveyed yet or may lack supporting data.",
        "The 100 m cell is a calculation unit. It does not mean the location is accurate to within 100 m.",
      ],
    },
    metrics: {
      heading: "Three measures",
      intro: "The three measures are different values and are never combined into one.",
      items: [
        {
          name: "Risk",
          meaning:
            "A relative index within Gyeongju, based on closeness to known cultural heritage, how similar the surroundings are and more.",
        },
        {
          name: "Data confidence",
          meaning:
            "How complete the data used at the location is. It is calculated separately from risk, but it drops the farther you are from known heritage sites, because there is less to compare with.",
        },
        {
          name: "Prediction uncertainty",
          meaning:
            "How much the score changes when it is calculated several times with slightly different conditions. The larger it is, the more easily the score moves.",
        },
      ],
    },
    analysisLimits: { heading: "Limitations of the analysis results" },
    retrievedAt: (date: string) => `Collected ${date}`,
    noRetrieved: "No collection record",
    data: {
      lead: "The only data this screen uses now is the basemap.",
      leadWithAnalysis: "This screen now uses the basemap and the analysis data.",
      leadAnalysisOnly:
        "No basemap is selected, so only the analysis data is used now. Choose the standard map to use the basemap too.",
      basemapHeading: "Basemap",
      analysisHeading: "Data used in the analysis",
      noAttribution: "There is no attribution text to show.",
      leadNone: "No basemap is selected, so no data is used now. Choose the standard map to use the map below.",
      rows: {
        name: "Name",
        provider: "Provider",
        credit: "Attribution",
        purpose: "Use",
        crs: "Coordinate system",
        status: "Data status",
        retrieved: "Collected",
        terms: "Terms of use",
      },
      defaultBasemap: {
        name: "OpenFreeMap standard map (Positron style)",
        providerText: "OpenFreeMap",
        providerUrl: "https://openfreemap.org",
        creditPrefix: "OpenFreeMap",
        creditOpenMapTilesText: "© OpenMapTiles",
        creditOpenMapTilesUrl: "https://openmaptiles.org",
        creditMiddle: "Data from",
        creditOsmText: "OpenStreetMap",
        creditOsmUrl: "https://www.openstreetmap.org/copyright",
        terms:
          "Free and needs no API key. The service can go down; if it does, the map switches to a plain background.",
      },
      customBasemap: {
        name: "Basemap style set in the settings",
        provider: "Whoever set the style address",
        credit: "Shown at the bottom right of the map.",
        terms: "Follow the basemap provider's terms of use.",
      },
      purposeText: "Only for showing where places are on the screen. It is not used in the analysis.",
      crsText: "Screen display EPSG:3857",
      statusText: "Real map data (based on OpenStreetMap). It is not simulated data.",
      retrievedText: "Downloaded from the server each time you view the map, and not stored.",
    },
  },
};
