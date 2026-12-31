"use client";

/**
 * 다른 화면으로 가는 펼침 메뉴. 링크 목록이므로 `role="menu"`를 쓰지 않는다.
 * 480px 이하에서는 세 줄 아이콘만 보이고, 목록은 머리글 막대의 폭을 따라 열린다(막대가 `relative`여야 한다).
 */
import Link from "next/link";
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FocusEvent,
  type KeyboardEvent,
  type MouseEvent,
} from "react";
import { Button } from "@/components/button";
import { messages } from "@/lib/messages";
import { useScreens } from "@/lib/screens/use-screens";

interface ScreensMenuProps {
  /** 지금 화면의 주소. 목록에 없는 화면(지도)이면 비운다. */
  current?: string;
  /** 넓은 화면에서 목록을 단추의 어느 쪽 끝에 맞출지 */
  align: "start" | "end";
}

const ALIGN = { start: "left-0", end: "right-0" } as const;

const PANEL =
  "absolute top-full z-30 mt-1.5 max-h-[calc(100dvh-4.5rem)] w-[20rem] overflow-y-auto overscroll-contain " +
  "rounded-[3px] border border-line bg-surface p-1 shadow-lg forced-colors:border-[CanvasText] " +
  "[@media(max-width:480px)]:inset-x-2 [@media(max-width:480px)]:w-auto";

const ICON = { "aria-hidden": true, fill: "none", stroke: "currentColor", strokeWidth: 1.5 } as const;

export function ScreensMenu({ current, align }: ScreensMenuProps) {
  const screens = useScreens();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  // 바깥을 누르면 닫는다. 지도는 누름의 기본 동작을 막아 초점이 옮겨 가지 않으므로 초점만으로는 알 수 없다.
  useEffect(() => {
    if (!open) return;
    const pressed = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", pressed, true);
    return () => document.removeEventListener("pointerdown", pressed, true);
  }, [open]);

  const toggle = () => {
    // 눌러도 초점을 주지 않는 브라우저가 있다. Esc를 메뉴가 받을 수 있게 단추에 둔다.
    buttonRef.current?.focus();
    setOpen(!open);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Escape" || !open) return;
    // 뒤의 패널 닫기(app-shell)나 다른 Esc 처리로 넘기지 않는다.
    event.preventDefault();
    event.stopPropagation();
    setOpen(false);
    buttonRef.current?.focus();
  };

  const onBlur = (event: FocusEvent<HTMLDivElement>) => {
    // 다음 초점이 없으면(링크를 눌러도 초점을 주지 않는 브라우저) 바깥 누름 처리에 맡긴다.
    // 여기서 닫으면 링크가 눌리기 전에 사라진다.
    if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
  };

  const choose = (event: MouseEvent, href: string) => {
    const newTab = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
    if (href === current && !newTab) {
      // 지금 화면을 다시 열면 주소의 #(고른 항목)만 지워지고 화면은 그대로라 서로 어긋난다. 가지 않고 닫는다.
      event.preventDefault();
      buttonRef.current?.focus();
    }
    setOpen(false);
  };

  return (
    <div
      ref={rootRef}
      // 그리는 중의 Esc(use-zone-map)는 패널 안의 것을 건드리지 않는다. 열려 있는 동안만 이 표시를 붙여
      // Esc가 메뉴만 닫고 그리던 점은 남게 한다.
      data-panel-id={open ? "screens" : undefined}
      onKeyDown={onKeyDown}
      onBlur={onBlur}
      className="relative print:hidden [@media(max-width:480px)]:static"
    >
      <Button
        ref={buttonRef}
        variant={open ? "selected" : "secondary"}
        className="gap-1 max-sm:px-2 [@media(max-width:480px)]:w-7 [@media(max-width:480px)]:px-0"
        aria-label={messages.screens.name}
        aria-expanded={open}
        aria-controls={panelId}
        onClick={toggle}
      >
        <span className="[@media(max-width:480px)]:hidden">{messages.screens.button}</span>
        <svg {...ICON} viewBox="0 0 12 12" className="size-3 [@media(max-width:480px)]:hidden">
          <path d="M2.5 4.5 6 8l3.5-3.5" />
        </svg>
        <svg {...ICON} viewBox="0 0 16 16" className="hidden size-4 [@media(max-width:480px)]:block">
          <path d="M2 4h12M2 8h12M2 12h12" />
        </svg>
      </Button>
      {/* 빈 곳을 눌러도 초점이 메뉴 안에 남게 한다(Esc를 메뉴가 받고, 초점 이동으로 닫히지 않는다). */}
      <nav
        id={panelId}
        tabIndex={-1}
        aria-label={messages.screens.name}
        hidden={!open}
        className={`${PANEL} ${ALIGN[align]}`}
      >
        {open ? (
          <ul className="m-0 list-none p-0">
            {screens.map(({ href, text }, index) => {
              const here = href === current;
              const nameId = `${panelId}-name-${index}`;
              const descriptionId = `${panelId}-description-${index}`;
              return (
                <li key={href}>
                  <Link
                    href={href}
                    prefetch={false}
                    aria-current={here ? "page" : undefined}
                    aria-labelledby={nameId}
                    aria-describedby={descriptionId}
                    onClick={(event) => choose(event, href)}
                    className={`block rounded-[3px] py-1.5 pr-2 text-ink hover:bg-surface-2 ${
                      here ? "border-l-[3px] border-accent bg-accent-soft pl-2" : "pl-[11px]"
                    }`}
                  >
                    <span id={nameId} className={`block text-[14px] ${here ? "font-semibold" : "font-medium"}`}>
                      {text.name}
                    </span>
                    <span id={descriptionId} className="block text-[13px] leading-snug text-ink-2">
                      {text.description}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        ) : null}
      </nav>
    </div>
  );
}
