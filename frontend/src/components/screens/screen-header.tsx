/** 지도 말고 다른 화면들의 머리글: 지도로 돌아가는 링크, 다른 화면 메뉴, 언어 스위치, 제목. */
import Link from "next/link";
import { LanguageSwitch } from "@/components/language-switch";
import { ScreensMenu } from "./screens-menu";

interface ScreenHeaderProps {
  /** 지도로 돌아가는 링크의 글 */
  back: string;
  title: string;
  /** 지금 화면의 주소. 메뉴가 이 항목을 표시한다. */
  current: string;
  /** 인쇄에 링크 줄을 넣지 않는다. 제목은 언제나 남는다. */
  hideLinksInPrint?: boolean;
  /**
   * 인쇄하는 동안 `true`. 이때는 메뉴를 그리지 않는다. 접힌 것을 모두 펴고 찍는 화면(자료 품질)에
   * 닫힌 메뉴 단추(`aria-expanded="false"`)가 남지 않게 한다.
   */
  printing?: boolean;
}

export function ScreenHeader({ back, title, current, hideLinksInPrint = false, printing = false }: ScreenHeaderProps) {
  return (
    <header>
      <div className={`relative flex flex-wrap items-center justify-between gap-2${hideLinksInPrint ? " print:hidden" : ""}`}>
        <Link href="/" prefetch={false} className="inline-flex min-h-8 items-center text-ink underline underline-offset-2">
          {back}
        </Link>
        <div className="flex items-center gap-2">
          {printing ? null : <ScreensMenu current={current} align="end" />}
          <LanguageSwitch />
        </div>
      </div>
      <h1 className="m-0 mt-1 text-[18px] font-semibold">{title}</h1>
    </header>
  );
}
