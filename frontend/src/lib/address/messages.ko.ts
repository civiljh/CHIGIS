/**
 * 주소로 위치를 찾는 화면의 한국어 문구. 영어는 messages.en.ts에 같은 모양으로 둔다. 다른 파일은 messages.ts만 가져온다.
 * 어림한 자리를 "정확한 위치"라고 하지 않고, 점수를 확률로 부르지 않는다.
 */
import { apiKo } from "@/lib/api/messages.ko";

export const addressKo = {
  picker: {
    label: "주소로 찾기",
    placeholder: "도로명주소, 지번, 건물 이름",
    search: "찾기",
    empty: "주소를 적어 주세요.",
    searching: "찾는 중입니다.",
    results: "찾은 주소",
    /** 화면에는 보이지 않고 화면 낭독기에만 읽는다. */
    found: (count: string) => `${count}건을 찾았습니다.`,
    showing: (total: string, shown: string) => `모두 ${total}건 가운데 ${shown}건입니다. 번호까지 적으면 좁혀집니다.`,
    near: "그 번호는 자료에 없습니다. 가까운 번호를 보입니다.",
    none: "찾지 못했습니다. ‘첨성로 140-25’, ‘황남동 118-4’처럼 적거나 건물 이름을 적어 주세요.",
    didYouMean: "이 도로를 찾으셨나요?",
    /** 백틱 사이는 서버에서 실행하는 명령이라 고정폭 글꼴로 보인다. */
    unavailable:
      "주소 자료를 아직 만들지 않았습니다. 서버에서 `uv run chigis fetch`와 `uv run python -m chigis.address`를 차례로 실행하면 쓸 수 있습니다.",
  },

  /** 찾은 주소의 자리를 아는 정도. 색이 아니라 글자로 가른다. */
  quality: {
    official: "건물 출입구",
    building: "건물 근처",
    estimate: (meters: number) => `어림 ${meters}m`,
    area: "범위만 앎",
  },

  card: {
    region: "고른 주소",
    lot: "지번",
    postal: "우편번호",
    matchedLot: "관련 지번",
    entrance: "건물 출입구의 좌표입니다.",
    shops: (meters: number) =>
      `이 건물에 있는 가게의 좌표로 찍은 자리입니다. 실제 건물은 대개 원(${meters}m) 안에 있습니다.`,
    same_number: "번호가 같은 이웃 건물로 어림한 자리입니다.",
    road_shape: "도로 모양과 번호로 어림한 자리입니다.",
    neighbours: "앞뒤 번호의 건물로 어림한 자리입니다.",
    lots: "지번이 가까운 건물로 어림한 자리입니다.",
    estimateNote: (meters: number) =>
      `실제 건물은 대개 원(${meters}m) 안에 있습니다. 지도에서 건물을 찾아 누르면 그 격자를 봅니다.`,
    /** 동·리나 읍·면·동의 범위만 아는 주소 */
    unknownPosition: (area: string) => `이 주소의 자리는 모릅니다. ${area}의 대략적인 범위를 보입니다.`,
    withheld: (area: string) => `위치를 공개하지 않는 건물입니다. ${area}의 대략적인 범위를 보입니다.`,
    cellSelected: "표시한 자리의 격자를 골랐습니다. 건물이 다른 격자에 있으면 지도에서 누르세요.",
    viewCell: "이 자리의 격자 보기",
    clear: "지우기",
  },

  /** 개발 구역의 "주소나 좌표로 만들기" 칸 */
  zone: {
    filled: (label: string) => `‘${label}’의 자리로 채웠습니다.`,
    estimated: (label: string, meters: number) =>
      `‘${label}’의 어림한 자리로 채웠습니다. 실제 건물은 대개 ${meters}m 안에 있으니 지도에서 확인해 주세요.`,
    areaOnly: (area: string) =>
      `이 주소는 ${area}의 범위만 압니다. 지도에서 자리를 확인해 좌표를 넣거나 구역을 직접 그려 주세요.`,
    useName: (label: string) => `구역 이름으로 ‘${label}’ 쓰기`,
  },

  /** 연결 실패처럼 서버의 문장이 없는 오류. 한국어는 화면 공통 문장을 그대로 쓴다. */
  errors: {
    network: apiKo.network,
    timeout: apiKo.timeout,
    format: apiKo.format,
    server: apiKo.server,
  },
};
