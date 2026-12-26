"use client";

/**
 * 주소로 찾는 칸. 지도 위와 개발 구역 칸이 함께 쓴다.
 * 적는 동안 저절로 찾지 않는다. 새로 찾으면 앞선 요청은 버린다. 적은 글자는 이 칸 안에만 둔다.
 * 구역 칸은 form 안에 있을 수 있어 form을 만들지 않고 Enter를 직접 받는다.
 */
import {
  Fragment,
  useCallback,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from "react";
import { Button } from "@/components/button";
import { addressMessages } from "@/lib/address/messages";
import { qualityLabel } from "@/lib/address/sentences";
import { ApiError, isAbortError, type ApiErrorKind } from "@/lib/api";
import { searchAddresses, type AddressMatch, type AddressSearchResponse } from "@/lib/api/addresses";
import { formatCount } from "@/lib/format";
import { useLanguage, type Language } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";

const MAX_LENGTH = 100;

/** 문장은 담지 않는다. 언어를 바꾸면 그릴 때 다시 만든다. */
interface Failure {
  kind: ApiErrorKind;
  code: string | null;
  /** 서버가 준 문장 */
  message: string;
}

type Search =
  | { status: "closed" }
  | { status: "empty" }
  | { status: "searching" }
  | { status: "answered"; response: AddressSearchResponse }
  /** `wanted`와 `language`는 받은 때의 것이다. 서버가 적어 준 까닭은 언어를 바꾸면 다시 묻는다. */
  | { status: "failed"; failure: Failure; wanted: string; language: Language };

const CLOSED: Search = { status: "closed" };

function toFailure(error: unknown): Failure {
  return error instanceof ApiError
    ? { kind: error.kind, code: error.code, message: error.message }
    : { kind: "server", code: null, message: "" };
}

/** 서버가 까닭을 적어 준 문장(503 등)이 있는가 */
const fromServer = ({ kind, code }: Failure): boolean => kind === "server" && code !== null;

function failureSentence(failure: Failure, language: Language): ReactNode {
  if (fromServer(failure)) return <span lang={language === "ko" ? "ko" : undefined}>{failure.message}</span>;
  return addressMessages.errors[failure.kind];
}

/** 백틱 사이는 서버에서 실행하는 명령이라 고정폭 글꼴로 보인다. */
function withCode(sentence: string): ReactNode {
  return sentence
    .split("`")
    .map((part, index) => (index % 2 === 1 ? <code key={index}>{part}</code> : <Fragment key={index}>{part}</Fragment>));
}

interface Status {
  node: ReactNode;
  tone: "plain" | "warn" | "quiet";
}

/** 알리는 말. 결과를 모두 보일 때의 건수는 화면 낭독기에만 읽는다. */
function statusOf(search: Search, language: Language): Status | null {
  const text = addressMessages.picker;
  if (search.status === "closed") return null;
  if (search.status === "empty") return { node: text.empty, tone: "warn" };
  if (search.status === "searching") return { node: text.searching, tone: "plain" };
  if (search.status === "failed") return { node: failureSentence(search.failure, language), tone: "warn" };

  const { available, outcome, matches, total } = search.response;
  if (!available) return { node: withCode(text.unavailable), tone: "warn" };
  if (matches.length === 0) return { node: mixedText(text.none, language), tone: "plain" };
  if (outcome === "near") return { node: text.near, tone: "plain" };
  if (total > matches.length) {
    return { node: text.showing(formatCount(total), formatCount(matches.length)), tone: "plain" };
  }
  return { node: text.found(formatCount(matches.length)), tone: "quiet" };
}

const STATUS_CLASS: Readonly<Record<Status["tone"], string>> = {
  plain: "m-0 mt-1 text-[13px] text-ink-2",
  warn: "m-0 mt-1 text-[13px] text-warn-ink",
  quiet: "sr-only",
};

function Result({ match, onPick }: { match: AddressMatch; onPick: () => void }) {
  const text = addressMessages.card;
  const { road_address, building_name, lot_address, matched_lot, postal_code, place } = match;
  return (
    <button
      type="button"
      onClick={onPick}
      className="flex w-full cursor-pointer items-start gap-2 px-1 py-1.5 text-left hover:bg-surface-2 focus-visible:-outline-offset-2"
    >
      <span className="min-w-0 flex-1">
        <span className="block">
          <span lang="ko" className="font-medium">
            {road_address}
          </span>
          {building_name ? <span lang="ko"> {building_name}</span> : null}
        </span>
        <span className="block text-[13px] text-ink-2">
          <span lang="ko">{lot_address}</span> · {text.postal} {postal_code}
        </span>
        {matched_lot ? (
          <span className="block text-[13px] text-ink-2">
            {text.matchedLot} <span lang="ko">{matched_lot}</span>
          </span>
        ) : null}
      </span>
      <span className="shrink-0 rounded-[3px] border border-line px-1 text-[13px] leading-5">{qualityLabel(place)}</span>
    </button>
  );
}

export interface AddressPickerHandle {
  focus: () => void;
  /** 펼친 결과나 안내를 닫는다. */
  close: () => void;
}

interface AddressPickerProps {
  onChoose: (match: AddressMatch) => void;
  /** 펼친 결과나 안내가 없을 때 그 자리에 보인다(고른 주소의 카드). */
  children?: ReactNode;
  ref?: Ref<AddressPickerHandle>;
}

export function AddressPicker({ onChoose, children, ref }: AddressPickerProps) {
  const language = useLanguage();
  const inputId = useId();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<Search>(CLOSED);
  const pending = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);

  const cancel = useCallback((): void => {
    pending.current?.abort();
    pending.current = null;
  }, []);
  const close = useCallback((): void => {
    cancel();
    setSearch(CLOSED);
  }, [cancel]);
  useImperativeHandle(ref, () => ({ focus: () => input.current?.focus(), close }), [close]);
  useEffect(() => cancel, [cancel]);

  // 서버가 적어 준 까닭은 받은 때의 언어라서, 언어를 바꾸면 "찾는 중" 없이 다시 묻는다.
  useEffect(() => {
    if (search.status !== "failed" || search.language === language || !fromServer(search.failure)) return;
    const { wanted } = search;
    const controller = new AbortController();
    pending.current = controller;
    searchAddresses(wanted, { signal: controller.signal }).then(
      (response) => {
        if (pending.current === controller) setSearch({ status: "answered", response });
      },
      (error: unknown) => {
        if (pending.current !== controller || isAbortError(error)) return;
        setSearch({ status: "failed", failure: toFailure(error), wanted, language });
      },
    );
    return () => controller.abort();
  }, [language, search]);

  function choose(match: AddressMatch): void {
    close();
    onChoose(match);
  }

  async function run(written: string): Promise<void> {
    cancel();
    const wanted = written.trim();
    if (wanted === "") {
      setSearch({ status: "empty" });
      return;
    }
    const controller = new AbortController();
    pending.current = controller;
    setSearch({ status: "searching" });
    try {
      const response = await searchAddresses(wanted, { signal: controller.signal });
      // 그 사이에 다시 찾았거나 닫았으면 늦게 온 답이다.
      if (pending.current !== controller) return;
      const [only] = response.matches;
      if (response.outcome === "found" && response.total === 1 && only) choose(only);
      else setSearch({ status: "answered", response });
    } catch (error) {
      if (pending.current !== controller || isAbortError(error)) return;
      setSearch({ status: "failed", failure: toFailure(error), wanted, language });
    }
  }

  function searchRoad(road: string): void {
    setQuery(road);
    input.current?.focus();
    void run(road);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    // 한글을 조합하는 중의 키는 입력기의 것이다.
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    if (event.key === "Enter" && event.target === input.current) {
      // 구역 칸의 Enter가 구역을 만들지 않게 막는다.
      event.preventDefault();
      void run(query);
    } else if (event.key === "Escape" && search.status !== "closed") {
      // 펼친 것만 닫고 패널은 닫지 않는다.
      event.preventDefault();
      close();
      input.current?.focus();
    }
  }

  const text = addressMessages.picker;
  const status = statusOf(search, language);
  const matches = search.status === "answered" ? search.response.matches : [];
  const roads = search.status === "answered" && matches.length === 0 ? search.response.roads : [];

  return (
    <div role="search" aria-label={text.label} onKeyDown={handleKeyDown}>
      <label htmlFor={inputId} className="block text-[13px] font-medium">
        {text.label}
      </label>
      <div className="mt-0.5 flex gap-1">
        <input
          id={inputId}
          ref={input}
          type="text"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={text.placeholder}
          maxLength={MAX_LENGTH}
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="search"
          className="h-8 min-w-0 flex-1 rounded-[3px] border border-line bg-surface px-2 text-[14px]"
        />
        <Button onClick={() => void run(query)}>{text.search}</Button>
      </div>
      <p role="status" className={status ? STATUS_CLASS[status.tone] : "sr-only"}>
        {status?.node}
      </p>
      {roads.length > 0 ? (
        <div className="mt-1">
          <p className="m-0 text-[13px] font-medium">{text.didYouMean}</p>
          <ul className="m-0 mt-1 flex list-none flex-wrap gap-1 p-0">
            {roads.map((road) => (
              <li key={road}>
                <Button onClick={() => searchRoad(road)}>
                  <span lang="ko">{road}</span>
                </Button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {matches.length > 0 ? (
        <ul
          aria-label={text.results}
          className="m-0 mt-1 max-h-[50dvh] list-none overflow-y-auto border-t border-line p-0"
        >
          {matches.map((match) => (
            <li key={match.id} className="border-b border-line last:border-b-0">
              <Result match={match} onPick={() => choose(match)} />
            </li>
          ))}
        </ul>
      ) : null}
      {search.status === "closed" ? children : null}
    </div>
  );
}
