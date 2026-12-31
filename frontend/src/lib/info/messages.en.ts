/** "정보" 패널의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다. */
import type { Shape } from "@/lib/i18n/localized";
import type { infoKo } from "./messages.ko";

export const infoEn: Shape<typeof infoKo> = {
  groups: {
    guide: "Guide",
    cautions: "Please note",
    limits: "Limitations",
    map: "About the maps",
    sources: "Data sources",
  },

  guide: {
    usageHeading: "How to use it",
    usage: [
      "Click a place on the map to see the risk of that cell (100 m) and the evidence for it.",
      "Enter a Korean road-name address, lot number or building name at the top left of the map to go there.",
      "In ‘Zones’, draw a zone or make one from an address, then enter the conditions and analyze it.",
      "Print an analyzed zone as a report or save it as a PDF.",
      "In ‘Layers’, turn measures, reference data and the historical map on and off.",
    ],
    termsHeading: "Terms",
    terms: [
      {
        term: "Designated area",
        meaning: "The area of a heritage item designated by the national or a provincial government.",
      },
      {
        term: "Protection zone",
        meaning: "An area set separately around a designated item to protect it.",
      },
      {
        term: "National Treasure, Treasure, Historic Site",
        meaning: "Classes designated by the national government. There are also items designated by provinces, and modern and contemporary heritage registered by the national or a provincial government.",
      },
      {
        term: "Historic and cultural environment preservation area",
        meaning: "An area around designated areas and protection zones, with its extent set by provincial ordinance. Construction there may be subject to heritage impact diagnosis.",
      },
      {
        term: "Heritage impact diagnosis",
        meaning: "A procedure that looks at how construction could affect national heritage before it starts. It follows the National Heritage Impact Diagnosis Act, in force since 2025-02-14.",
      },
      {
        term: "Area with recorded buried heritage",
        meaning: "An area known to have buried heritage. CHIGIS does not have this data.",
      },
      {
        term: "Surface survey and excavation",
        meaning: "A surface survey looks for traces of heritage without digging; an excavation digs to confirm them. CHIGIS does not have data showing where surveys were done.",
      },
    ],
    moreHeading: "Learn more",
  },

  cautions: {
    consult:
      "Consult the responsible authority before you decide on a development plan. The things to check shown here are reference material that points to the related laws.",
    zoneStorage:
      "Zones you draw stay only in this browser until you delete them. Their shape and conditions are sent to the server for analysis, but the server does not store them. A GeoJSON file you import is read only in this browser.",
    addressPrivacy:
      "The address you enter is not stored and is looked up only inside this service's server. If you use the chosen address as a zone name, that name stays in this browser with the zone.",
    basemapTiles:
      "When the standard basemap is on, map tiles of the area you are viewing are downloaded from OpenFreeMap. If you choose ‘No basemap’, nothing is downloaded.",
    customBasemapTiles:
      "When the standard basemap is on, map tiles of the area you are viewing are downloaded from the basemap provider. If you choose ‘No basemap’, nothing is downloaded.",
  },

  limits: {
    waitingForMeta: "Once the analysis information arrives, the limitations of the analysis results are shown too.",
    missingHeading: "Data that could not be included",
    missing: (subject: string) =>
      `Not included because there is no data: ${subject}. No values were made up; they were left empty.`,
    missingWhy: "See why it could not be included",
    historyHeading: "Historical map",
    history: (median: string, max: string) => `It is typically ${median} off from today's map, and ${max} at most.`,
  },

  map: {
    historyHeading: "Historical map",
    terrainHeading: "Elevation and slope",
    terrain:
      "Elevation and slope were calculated from Copernicus DEM GLO-30 (about 30 m). It includes the height of trees and buildings, so in places it reads higher than the actual ground. No contour lines are drawn; click a cell to see the values there.",
    analysisHeading: "Analysis results and reference data",
    metricsTerm: "Risk, confidence and uncertainty",
    computed: (cellSize: string, date: string, id: string) =>
      `Values for ${cellSize} m cells, calculated ${date}, analysis ID ${id}`,
    zonesTerm: "Designated areas and protection zones",
    baseTerm: "Rivers and boundary",
    material: (title: string, collected: string) => `${title}, ${collected}`,
  },

  sources: {
    overlayHeading: "Data laid over the map",
    overlayName: "Historical map",
    addressHeading: "Data used to find addresses",
    basisDate: (value: string) => `As of ${value}`,
    noBasisDate: "Date unknown",
  },

  address: {
    heading: "Places found by address",
    failed: "Could not load the information about the address data.",
    retry: "Try again",
    retryName: "Try again: address data information",
    placesCaption: (count: string) => `How the positions of ${count} addresses were found`,
    columns: { basis: "Basis", count: "Addresses", percent: "Share" },
    basis: {
      official: "Building entrance",
      building: (meters: string) => `Near the building, ${meters} m`,
      estimate: (meters: string) => `Estimate, ${meters} m`,
      area: "Area only",
    },
    testsCaption: "Test results by distance",
    testColumns: {
      distance: "Distance",
      hidden: "Share found within the distance after hiding and searching again",
      independent: "Compared with OpenStreetMap house numbers",
    },
    distance: (meters: string) => `${meters} m`,
    inside: (count: string, inside: string) => `${inside} of ${count}`,
    fewSamples: "Too few to judge",
    noValue: "No value",
  },
};
