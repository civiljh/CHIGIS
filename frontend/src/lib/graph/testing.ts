/**
 * 시험용 관계 자료. 유산·인물·절·문헌과 문장은 모두 지어낸 것이며 실제 유산·설명문이 아니다.
 * 시험 파일과 E2E에서만 가져다 쓴다(Playwright가 읽으므로 `@/`는 형식만 가져온다).
 */
import type {
  GraphEntity,
  GraphHeritage,
  GraphMention,
  GraphOccurrence,
  GraphRelation,
  GraphResult,
  MentionVia,
} from "@/lib/api/graph";

export const code = (n: number): string => String(n).padStart(17, "0");

export const SITE = {
  pagoda: code(1),
  tomb: code(2),
  fort: code(3),
  academy: code(4),
  rock: code(5),
  temple: code(6),
  stele: code(7),
  relic: code(8),
  longName: code(21),
  pavilion: code(22),
} as const;

export const NAME = {
  king: "person:가온왕",
  monk: "person:나래대사",
  temple: "temple:시험용 가온사",
  farTemple: "temple:먼마을사",
  book: "text:시험용 기록",
} as const;

/** 23자. 실제 유산 이름의 가장 긴 길이와 같게 해 잘림을 본다. */
export const LONG_NAME = "시험용 아주 긴 이름의 하늘마루 누리빛 탑";

export function makeHeritage(n: number, overrides: Partial<GraphHeritage> = {}): GraphHeritage {
  return {
    code: code(n),
    name: `시험용 자람 유산 ${n}`,
    designation: "시험 종목",
    type: "living",
    era: "시험 시대",
    lon: 129.2 + (n % 10) * 0.01,
    lat: 35.8 + (n % 7) * 0.01,
    relocated: false,
    ...overrides,
  };
}

export function makeEntity(id: string, overrides: Partial<GraphEntity> = {}): GraphEntity {
  const [kind, name] = id.split(":") as [GraphEntity["kind"], string];
  return {
    id,
    kind,
    name,
    role: null,
    dynasty: null,
    reign_start: null,
    in_gyeongju: null,
    place: null,
    category: null,
    ...overrides,
  };
}

/** 문장마다 그 이름이 나온 모든 자리(코드 포인트 단위) */
export function occurrencesOf(
  sentences: readonly string[],
  name: string,
  extra: Partial<GraphOccurrence> = {},
): GraphOccurrence[] {
  return sentences.flatMap((sentence, at) => {
    const found: GraphOccurrence[] = [];
    for (let from = sentence.indexOf(name); from >= 0; from = sentence.indexOf(name, from + name.length)) {
      const start = Array.from(sentence.slice(0, from)).length;
      const end = start + Array.from(name).length;
      found.push({ sentence: at, start, end, regnal_year: null, year: null, ok: null, ...extra });
    }
    return found;
  });
}

export function makeMention(
  heritage: string,
  entity: string,
  occurrences: readonly GraphOccurrence[],
  via: readonly MentionVia[] = ["text"],
): GraphMention {
  return { heritage, entity, via, occurrences };
}

const relation = (a: string, b: string, kind: GraphRelation["kind"], value: number | null): GraphRelation => ({
  a,
  b,
  kind,
  value,
});

/** 230자가 넘는 문장(실제 문장의 가장 긴 길이를 넘긴다) */
const LONG_SENTENCE = `먼마을사에서 옮겨 온 것으로 전한다는 ${"아주 길게 이어지는 시험 문장이며 ".repeat(12)}여기에서 끝납니다.`;

const SENTENCES: Record<string, readonly string[]> = {
  [SITE.pagoda]: [
    "가온왕 3년(102)에 나래대사가 시험용 가온사를 지었다는 시험 문장입니다.",
    "시험용 기록에는 가온왕이 탑을 보았다고 적은 시험 문장입니다.",
    LONG_SENTENCE,
  ],
  [SITE.tomb]: ["가온왕 1년(999)에 쌓았다고 전하는 시험 문장입니다."],
  [SITE.fort]: ["나래대사가 머물렀다는 시험 문장입니다."],
  [SITE.temple]: ["이곳은 시험용 가온사의 터라는 시험 문장입니다."],
  [SITE.longName]: ["시험용 기록과 먼마을사를 함께 적은 시험 문장입니다."],
  [SITE.pavilion]: ["시험용 가온사에서 옮겨 왔다는 시험 문장입니다."],
};

/** 가온왕이 여덟 곳에 더 나와 근거 묶음이 여섯 곳을 넘는다. */
const KING_SITES = [9, 10, 11, 12, 13, 14, 15, 16];
for (const n of KING_SITES) SENTENCES[code(n)] = [`가온왕의 이야기가 있는 시험 문장 ${n}번입니다.`];

const HERITAGE: readonly GraphHeritage[] = [
  makeHeritage(1, {
    name: "시험용 가온사 삼층석탑",
    designation: "보물",
    type: "buddhist",
    era: "시험 시대 8세기",
    lon: 129.3,
    lat: 35.84,
  }),
  makeHeritage(2, { name: "시험용 나래 고분", designation: "사적", type: "tomb", era: null, lon: 129.301, lat: 35.841 }),
  makeHeritage(3, { name: "시험용 다온 산성", designation: "사적", type: "fortress", lon: 129.31, lat: 35.85 }),
  makeHeritage(4, { name: "시험용 라온 서원", relocated: true, lon: 129.29, lat: 35.83 }),
  makeHeritage(5, { name: "시험용 마루 바위", designation: "천연 시험", type: null, era: null, lon: 129.1, lat: 35.9 }),
  makeHeritage(6, { name: "시험용 바다 절터", type: "buddhist", lon: 129.302, lat: 35.842 }),
  makeHeritage(7, { name: "시험용 사랑 비석", lon: 129.3001, lat: 35.8401 }),
  makeHeritage(8, { name: "시험용 나래대사 부도", type: "buddhist", lon: 129.15, lat: 35.76 }),
  ...Array.from({ length: 12 }, (_, index) => makeHeritage(9 + index)),
  makeHeritage(21, { name: LONG_NAME, type: "buddhist", lon: 129.305, lat: 35.845 }),
  makeHeritage(22, { name: "시험용 차오름 누각", lon: 129.35, lat: 35.78 }),
];

const ENTITIES: readonly GraphEntity[] = [
  makeEntity(NAME.king, { role: "왕", dynasty: "시험나라", reign_start: 100 }),
  makeEntity(NAME.monk, { role: "승려", dynasty: "시험나라" }),
  makeEntity(NAME.farTemple, { in_gyeongju: false, place: "시험 고을" }),
  makeEntity(NAME.temple, { in_gyeongju: true }),
  makeEntity(NAME.book, { category: "시험 문서" }),
];

const find = (site: string, name: string, extra: Partial<GraphOccurrence> = {}): GraphOccurrence[] =>
  occurrencesOf(SENTENCES[site]!, name, extra);

const MENTIONS: readonly GraphMention[] = [
  makeMention(SITE.pagoda, NAME.king, [
    ...occurrencesOf([SENTENCES[SITE.pagoda]![0]!], "가온왕", { regnal_year: 3, year: 102, ok: true }),
    ...find(SITE.pagoda, "가온왕").filter((found) => found.sentence === 1),
  ]),
  makeMention(SITE.pagoda, NAME.monk, find(SITE.pagoda, "나래대사")),
  makeMention(SITE.pagoda, NAME.farTemple, find(SITE.pagoda, "먼마을사")),
  makeMention(SITE.pagoda, NAME.temple, find(SITE.pagoda, "시험용 가온사"), ["name", "text"]),
  makeMention(SITE.pagoda, NAME.book, find(SITE.pagoda, "시험용 기록")),
  makeMention(SITE.tomb, NAME.king, find(SITE.tomb, "가온왕", { regnal_year: 1, year: 999, ok: false })),
  makeMention(SITE.fort, NAME.monk, find(SITE.fort, "나래대사")),
  makeMention(SITE.temple, NAME.temple, find(SITE.temple, "시험용 가온사")),
  makeMention(SITE.relic, NAME.monk, [], ["name"]),
  ...KING_SITES.map((n) => makeMention(code(n), NAME.king, find(code(n), "가온왕"))),
  makeMention(SITE.longName, NAME.farTemple, find(SITE.longName, "먼마을사")),
  makeMention(SITE.longName, NAME.book, find(SITE.longName, "시험용 기록")),
  makeMention(SITE.pavilion, NAME.temple, find(SITE.pavilion, "시험용 가온사")),
];

/** 시험용 삼층석탑의 이웃: 같은 구역 1, 겹침 2, 500m 안 15(맞닿음 1 포함) */
const RELATIONS: readonly GraphRelation[] = [
  relation(SITE.pagoda, SITE.tomb, "overlap", 3240.7),
  relation(SITE.tomb, SITE.pagoda, "inside", null),
  relation(SITE.pagoda, SITE.fort, "near", 120.4),
  relation(SITE.pagoda, SITE.academy, "near", 0),
  relation(SITE.pagoda, SITE.temple, "inside", null),
  relation(SITE.pagoda, SITE.temple, "overlap", 0.5),
  relation(SITE.pagoda, SITE.stele, "overlap", 500),
  relation(SITE.pagoda, SITE.stele, "same", null),
  ...Array.from({ length: 12 }, (_, index) => relation(SITE.pagoda, code(9 + index), "near", 210 + 10 * index)),
  relation(SITE.pagoda, SITE.longName, "near", 490.5),
  relation(SITE.tomb, SITE.fort, "near", 300),
];

export function makeGraphResult(overrides: Partial<GraphResult> = {}): GraphResult {
  const result: GraphResult = {
    schema_version: 1,
    created_at: "2026-01-02",
    analysis_id: "R1-0000000000",
    inputs: {
      context_sha256: "0".repeat(64),
      attributes_sha256: "1".repeat(64),
      descriptions_sha256: "2".repeat(64),
      dictionary_sha256: "3".repeat(64),
      dictionary_version: 1,
    },
    spatial: { near_distance_m: 500, method: "postgis", postgis_version: "0.0.0", verified: true },
    heritage: HERITAGE,
    entities: ENTITIES,
    sentences: SENTENCES,
    mentions: MENTIONS,
    relations: RELATIONS,
    summary: {
      heritage_count: 0,
      entity_count: 0,
      mention_count: 0,
      relation_count: 0,
      ambiguous_names: [
        { name: "가온", count: 2 },
        { name: "나래", count: 1 },
      ],
      regnal_checked: 2,
      regnal_mismatched: 1,
      heritage_without_mention: 0,
      heritage_without_relation: 0,
    },
    notes: ["시험용 읽는 법 문장입니다.", "시험용 한계 문장입니다."],
    ...overrides,
  };
  if (overrides.summary !== undefined) return result;
  // 수는 만든 목록에서 센다.
  const mentioned = new Set(result.mentions.map((item) => item.heritage));
  const related = new Set(result.relations.flatMap((item) => [item.a, item.b]));
  return {
    ...result,
    summary: {
      ...result.summary,
      heritage_count: result.heritage.length,
      entity_count: result.entities.length,
      mention_count: result.mentions.length,
      relation_count: result.relations.length,
      heritage_without_mention: result.heritage.filter((site) => !mentioned.has(site.code)).length,
      heritage_without_relation: result.heritage.filter((site) => !mentioned.has(site.code) && !related.has(site.code))
        .length,
    },
  };
}
