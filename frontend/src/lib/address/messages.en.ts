/** 주소로 위치를 찾는 화면의 영어 문구. messages.ko.ts와 같은 열쇠, 같은 함수 모양이어야 한다. */
import { apiEn } from "@/lib/api/messages.en";
import type { Shape } from "@/lib/i18n/localized";
import type { addressKo } from "./messages.ko";

export const addressEn = {
  picker: {
    label: "Find by address",
    placeholder: "Korean address or building name",
    search: "Search",
    empty: "Enter an address.",
    searching: "Searching.",
    results: "Addresses found",
    found: (count: string) => `Found ${count} addresses.`,
    showing: (total: string, shown: string) =>
      `Showing ${shown} of ${total} addresses. Add a building number to narrow them down.`,
    near: "That number is not in the data. Showing the closest numbers.",
    none: "Nothing found. Enter it in Korean: a road address such as ‘첨성로 140-25’, a lot number such as ‘황남동 118-4’, or a building name.",
    didYouMean: "Did you mean this road?",
    unavailable:
      "Address data has not been built yet. On the server, run `uv run chigis fetch` and then `uv run python -m chigis.address`.",
  },

  quality: {
    official: "Building entrance",
    building: "Near the building",
    estimate: (meters: number) => `Estimate, ${meters} m`,
    area: "Area only",
  },

  card: {
    region: "Selected address",
    lot: "Lot number",
    postal: "Postal code",
    matchedLot: "Related lot number",
    entrance: "This is the coordinate of the building entrance.",
    shops: (meters: number) =>
      `Placed at the registered position of a shop in this building. The building is usually inside the ${meters} m circle.`,
    same_number: "Estimated from a nearby building that shares the main number.",
    road_shape: "Estimated from the road line and the building number.",
    neighbours: "Estimated from the buildings numbered before and after it.",
    lots: "Estimated from a building on a nearby lot number.",
    estimateNote: (meters: number) =>
      `The building is usually inside the ${meters} m circle. Find it on the map and click it to see that cell.`,
    unknownPosition: (area: string) =>
      `The position of this address is not known. The map shows the approximate extent of ${area}.`,
    withheld: (area: string) =>
      `The position of this building is not published. The map shows the approximate extent of ${area}.`,
    cellSelected: "The cell at the mark is selected. If the building is in another cell, click it on the map.",
    viewCell: "View this cell",
    clear: "Clear",
  },

  zone: {
    filled: (label: string) => `Filled in with the position of ‘${label}’.`,
    estimated: (label: string, meters: number) =>
      `Filled in with an estimated position for ‘${label}’. The building is usually within ${meters} m, so check it on the map.`,
    areaOnly: (area: string) =>
      `Only the extent of ${area} is known for this address. Check the place on the map, then enter coordinates or draw the zone.`,
    useName: (label: string) => `Use ‘${label}’ as the zone name`,
  },

  errors: {
    network: apiEn.network,
    timeout: apiEn.timeout,
    format: apiEn.format,
    server: apiEn.server,
  },
} satisfies Shape<typeof addressKo>;
