import "@/test-utils/trailing-slash";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import {
  Disclosure,
  ExternalLink,
  InternalLink,
  LevelBadge,
  LevelBar,
  LevelSwatch,
  Notice,
  ScoreBar,
  Section,
} from "@/components/ui";
import { mapColor } from "@/components/ui/fill";
import type { ClassShare, Level } from "@/lib/api";
import { PALETTES, UNCERTAINTY_DOTS } from "@/lib/metrics";

const LEVELS = [1, 2, 3, 4, 5] as const;

/** jsdom은 색을 rgb()로 바꿔 적는다. */
function rgb(hex: string): string {
  const [r, g, b] = [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));
  return `rgb(${r}, ${g}, ${b})`;
}

const channels = (hex: string) => [1, 3, 5].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));

/** `under` 위에 `color`를 `opacity`로 칠하면 지도에서 보이는 색 */
function blend(color: string, under: string, opacity: number): string {
  const back = channels(under);
  const mixed = channels(color).map((value, i) => Math.round(value * opacity + back[i]! * (1 - opacity)));
  return `#${mixed.map((value) => value.toString(16).padStart(2, "0")).join("")}`;
}

/** 눈에 보이는 색 차이에 가까운 OKLab 거리(×100) */
function colorDistance(a: string, b: string): number {
  const oklab = (hex: string) => {
    const [r, g, blue] = channels(hex).map((value) => {
      const v = value / 255;
      return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    }) as [number, number, number];
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * blue);
    const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * blue);
    const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * blue);
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ];
  };
  const [x, y] = [oklab(a), oklab(b)];
  return 100 * Math.hypot(...x.map((value, i) => value - y[i]!));
}

/** 꾸밈용 색 칸이나 막대 안에서 색이 있는 요소들 */
const painted = (container: HTMLElement) =>
  [...container.querySelectorAll<HTMLElement>("[style]")].filter((node) => node.style.backgroundColor !== "");

describe("LevelSwatch", () => {
  it.each(LEVELS)("%s등급은 지표의 색을 쓰고, 읽어 주지 않는다", (level) => {
    const { container } = render(<LevelSwatch metric="confidence" level={level} />);

    const swatch = container.firstElementChild as HTMLElement;
    expect(swatch).toHaveAttribute("aria-hidden", "true");
    expect(swatch.textContent).toBe("");
    expect(swatch.style.backgroundColor).toBe(rgb(PALETTES.confidence[level - 1] ?? ""));
    expect(swatch.style.backgroundImage).toBe("");
    // 인쇄할 때 배경색이 빠지지 않게 한다.
    expect(swatch).toHaveClass("[print-color-adjust:exact]");
  });

  it.each(LEVELS)("불확실성 %s등급에는 점무늬를 겹친다(1–3은 진한 점, 4–5는 밝은 점)", (level: Level) => {
    const { container } = render(<LevelSwatch metric="uncertainty" level={level} />);

    const swatch = container.firstElementChild as HTMLElement;
    const dot = level <= 3 ? UNCERTAINTY_DOTS.dark : UNCERTAINTY_DOTS.light;
    expect(swatch.style.backgroundColor).toBe(rgb(PALETTES.uncertainty[level - 1] ?? ""));
    expect(swatch.style.backgroundImage).toContain("radial-gradient");
    expect(swatch.style.backgroundImage).toContain(dot);
    expect(swatch.style.backgroundSize).toBe(`${UNCERTAINTY_DOTS.spacingPx}px ${UNCERTAINTY_DOTS.spacingPx}px`);
  });
});

describe("지도에 보이는 색", () => {
  it("배경지도의 땅(#f2f3f0)과 숲(#dce0dc)의 가운데 색 위에 지표 색을 불투명도만큼 섞은 색이다", () => {
    expect(mapColor("#82241e", 0)).toBe("#e7eae6");
    expect(mapColor("#82241e", 1)).toBe("#82241e");
    expect(PALETTES.risk.map((color) => mapColor(color, 0.72))).toEqual(["#f4d1b1", "#efb08b", "#e38b69", "#c66d5c", "#9e5b56"]);
  });

  it("땅과 숲 위에서 지도에 보이는 색은 자기 등급의 범례 색에 가장 가깝다(세 지표, 불투명도 40·72·100%)", () => {
    const wrong: string[] = [];
    for (const metric of ["risk", "confidence", "uncertainty"] as const) {
      for (const [ground, under] of [["땅", "#f2f3f0"], ["숲", "#dce0dc"]] as const) {
        for (const opacity of [0.4, 0.72, 1]) {
          const legend = PALETTES[metric].map((color) => mapColor(color, opacity));
          PALETTES[metric].forEach((color, index) => {
            const seen = blend(color, under, opacity);
            const distances = legend.map((other) => colorDistance(seen, other));
            if (distances.some((d, i) => i !== index && d <= distances[index]!)) {
              wrong.push(`${metric} ${index + 1}등급 ${ground} ${opacity * 100}%`);
            }
          });
        }
      }
    }
    expect(wrong).toEqual([]);
  });

  it("색 칸에 불투명도를 주면 지도에 보이는 색을 쓴다. 0%면 바탕색이다", () => {
    const { container, rerender } = render(<LevelSwatch metric="risk" level={5} mapOpacity={0.72} />);
    const swatch = () => container.firstElementChild as HTMLElement;
    expect(swatch().style.backgroundColor).toBe(rgb("#9e5b56"));

    rerender(<LevelSwatch metric="risk" level={5} mapOpacity={0} />);
    expect(swatch().style.backgroundColor).toBe(rgb("#e7eae6"));
  });

  it("불확실성의 점은 지도처럼 0%보다 크면 정한 색 그대로이고 0%면 없다", () => {
    const { container, rerender } = render(<LevelSwatch metric="uncertainty" level={4} mapOpacity={0.01} />);
    const swatch = () => container.firstElementChild as HTMLElement;
    expect(swatch().style.backgroundImage).toContain(UNCERTAINTY_DOTS.light);
    expect(swatch().style.backgroundColor).toBe(rgb(mapColor(PALETTES.uncertainty[3], 0.01)));

    rerender(<LevelSwatch metric="uncertainty" level={4} mapOpacity={0} />);
    expect(swatch().style.backgroundImage).toBe("");
    expect(swatch().style.backgroundColor).toBe(rgb("#e7eae6"));
  });
});

describe("LevelBadge", () => {
  it("색 칸과 등급 이름을 함께 보인다(색만으로 뜻을 전하지 않는다)", () => {
    const { container } = render(<LevelBadge metric="risk" level={4} label="높음" />);

    expect(screen.getByText("높음")).toBeVisible();
    expect(container.querySelector("[aria-hidden='true']")).not.toBeNull();
    expect(painted(container)[0]?.style.backgroundColor).toBe(rgb(PALETTES.risk[3]));
    expect(container.textContent).toBe("높음");
  });
});

describe("ScoreBar", () => {
  it("이름과 점수를 글자로 보이고, 화면 낭독기에는 등급도 알린다", () => {
    const { container } = render(<ScoreBar metric="risk" level={4} score={78.1} label="환경 유사도" />);

    expect(screen.getByText("환경 유사도")).toBeVisible();
    expect(screen.getByText("78.1")).toBeVisible();
    expect(screen.getByText("5단계 중 4단계")).toHaveClass("sr-only");
    // 읽는 순서: 이름, 점수, 등급
    expect(container.textContent).toBe("환경 유사도 78.1 5단계 중 4단계");
  });

  it("막대는 장식이며 점수만큼 채운다", () => {
    const { container } = render(<ScoreBar metric="confidence" level={5} score={100} label="데이터 신뢰도" />);

    const [fill] = painted(container);
    expect(fill?.closest("[aria-hidden='true']")).not.toBeNull();
    expect(fill).toHaveClass("[print-color-adjust:exact]");
    expect(fill?.style.width).toBe("100%");
    expect(fill?.style.backgroundColor).toBe(rgb(PALETTES.confidence[4]));
    expect(screen.getByText("100.0")).toBeInTheDocument();
  });

  it("불확실성 막대에도 점무늬가 있다", () => {
    const { container } = render(<ScoreBar metric="uncertainty" level={2} score={7.5} label="예측 불확실성" />);

    expect(painted(container)[0]?.style.backgroundImage).toContain(UNCERTAINTY_DOTS.dark);
    expect(painted(container)[0]?.style.width).toBe("7.5%");
  });

  it("0점은 비우고 숫자는 보인다", () => {
    const { container } = render(<ScoreBar metric="risk" level={1} score={0} label="환경 유사도" />);

    expect(painted(container)[0]?.style.width).toBe("0%");
    expect(screen.getByText("0.0")).toBeVisible();
  });
});

const SHARES: ClassShare[] = [
  { level: 1, label: "매우 낮음", area_m2: 0, percent: 0 },
  { level: 2, label: "낮음", area_m2: 10_000, percent: 19.6 },
  { level: 3, label: "보통", area_m2: 20_000, percent: 39.2 },
  { level: 4, label: "높음", area_m2: 15_000, percent: 29.4 },
  { level: 5, label: "매우 높음", area_m2: 6_000, percent: 11.8 },
];

describe("LevelBar", () => {
  const bar = (metric: "risk" | "uncertainty" = "risk", shares: readonly ClassShare[] = SHARES) =>
    render(<LevelBar metric={metric} shares={shares} label="구역 안 위험도 등급별 면적" />);

  it("이름을 보이고, 등급마다 이름과 비율을 글자로 적은 목록이 있다(0%도 적는다)", () => {
    bar();

    expect(screen.getByText("구역 안 위험도 등급별 면적")).toBeVisible();
    const list = screen.getByRole("list", { name: "구역 안 위험도 등급별 면적" });
    expect(within(list).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "매우 낮음 0.0%",
      "낮음 19.6%",
      "보통 39.2%",
      "높음 29.4%",
      "매우 높음 11.8%",
    ]);
  });

  it("막대에는 0%인 등급을 그리지 않고 비율만큼 나눈다", () => {
    const { container } = bar();

    const segments = painted(container).filter((node) => node.closest("[data-part='bar']"));
    expect(segments.map((node) => node.style.backgroundColor)).toEqual(PALETTES.risk.slice(1).map(rgb));
    expect(segments.map((node) => node.style.flexGrow)).toEqual(["19.6", "39.2", "29.4", "11.8"]);
    for (const segment of segments) expect(segment).toHaveClass("[print-color-adjust:exact]");
    expect(container.querySelector("[data-part='bar']")).toHaveAttribute("aria-hidden", "true");
  });

  it("흑백 인쇄에서도 경계가 보이게 조각 사이를 띄운다", () => {
    const { container } = bar();

    expect(container.querySelector("[data-part='bar']")).toHaveClass("gap-0.5", "bg-surface");
  });

  it("불확실성 조각에는 점무늬가 있다", () => {
    const { container } = bar("uncertainty");

    const segments = painted(container).filter((node) => node.closest("[data-part='bar']"));
    expect(segments).toHaveLength(4);
    expect(segments[0]?.style.backgroundImage).toContain(UNCERTAINTY_DOTS.dark);
    expect(segments[3]?.style.backgroundImage).toContain(UNCERTAINTY_DOTS.light);
  });

  it("모두 0%이면 빈 막대와 목록을 보인다", () => {
    const { container } = bar("risk", SHARES.map((share) => ({ ...share, percent: 0, area_m2: 0 })));

    expect(painted(container).filter((node) => node.closest("[data-part='bar']"))).toHaveLength(0);
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
  });
});

function ToggleHarness({ onToggle }: { onToggle: (open: boolean) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Disclosure
        id="deductions"
        title="감점 이유"
        summary="3건"
        open={open}
        onToggle={(next) => {
          onToggle(next);
          setOpen(next);
        }}
      >
        <button type="button">안의 버튼</button>
      </Disclosure>
      <button type="button">다음 버튼</button>
    </>
  );
}

describe("Disclosure", () => {
  it("제목 버튼이 펼침 상태와 내용을 알리고, 접히면 내용을 숨긴다", () => {
    render(<ToggleHarness onToggle={() => {}} />);

    const title = screen.getByRole("button", { name: /감점 이유/ });
    expect(title).toHaveAttribute("aria-expanded", "false");
    expect(title).toHaveAccessibleName(/3건/);
    const content = document.getElementById(title.getAttribute("aria-controls") ?? "");
    expect(content).not.toBeNull();
    expect(content).toHaveAttribute("aria-labelledby", title.id);
    expect(content).toHaveAttribute("hidden");
    expect(screen.getByText("안의 버튼")).not.toBeVisible();
  });

  it("키보드로 접고 편다", async () => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    render(<ToggleHarness onToggle={onToggle} />);
    const title = screen.getByRole("button", { name: /감점 이유/ });

    await user.tab();
    expect(title).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(onToggle).toHaveBeenLastCalledWith(true);
    expect(title).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "안의 버튼" })).toBeVisible();

    await user.keyboard(" ");

    expect(onToggle).toHaveBeenLastCalledWith(false);
    expect(screen.getByText("안의 버튼")).not.toBeVisible();
  });

  it("누를 수 있는 높이가 32px 이상이다", () => {
    render(<ToggleHarness onToggle={() => {}} />);

    expect(screen.getByRole("button", { name: /감점 이유/ })).toHaveClass("min-h-8");
  });

  it("요약 없이도 쓸 수 있다", () => {
    render(
      <Disclosure id="plain" title="출처" open onToggle={() => {}}>
        내용
      </Disclosure>,
    );

    expect(screen.getByRole("button")).toHaveAccessibleName("출처");
    expect(screen.getByRole("group", { name: "출처" })).toHaveTextContent("내용");
  });

  // 구역 화면(ZONE-001B)이 `headingLevel` 없이 쓰고 있어, 그때의 마크업을 그대로 고정한다.
  it("headingLevel을 주지 않으면 제목 요소 없이 지금까지의 마크업 그대로다", () => {
    const show = (open: boolean) =>
      render(
        <Disclosure id="plain" title="출처" summary="2건" open={open} onToggle={() => {}}>
          내용
        </Disclosure>,
      );
    const button = (expanded: boolean, rotated: string) =>
      `<button type="button" id="plain-title" aria-expanded="${expanded}" aria-controls="plain-content" class="flex min-h-8 w-full cursor-pointer items-center gap-2 py-1.5 text-left hover:bg-surface-2">` +
      `<svg aria-hidden="true" viewBox="0 0 12 12" class="size-3 shrink-0 text-ink-2 ${rotated}"><path d="M4 2.5 8 6 4 9.5" fill="none" stroke="currentColor" stroke-width="1.5"></path></svg>` +
      `<span class="min-w-0 flex-1 font-medium">출처</span> <span class="text-[13px] text-ink-2">2건</span></button>`;
    const whole = (expanded: boolean, rotated: string) =>
      `<div id="plain" class="border-t border-line first:border-t-0">${button(expanded, rotated)}` +
      `<div id="plain-content" role="group" aria-labelledby="plain-title"${expanded ? "" : ' hidden=""'} class="pb-2 pl-5">내용</div></div>`;

    const opened = show(true);
    expect(opened.container.innerHTML).toBe(whole(true, "rotate-90"));
    opened.unmount();
    expect(show(false).container.innerHTML).toBe(whole(false, ""));
  });

  it.each([3, 4, 5] as const)("headingLevel=%s이면 버튼을 그 단계의 제목으로 감싼다", async (level) => {
    const user = userEvent.setup();
    const onToggle = vi.fn();
    render(
      <Disclosure id="titled" title="출처" summary="2건" headingLevel={level} open={false} onToggle={onToggle}>
        내용
      </Disclosure>,
    );

    const heading = screen.getByRole("heading", { level, name: "출처 2건" });
    const title = within(heading).getByRole("button", { name: "출처 2건" });
    expect(heading.children).toHaveLength(1);
    expect(title).toHaveAttribute("aria-expanded", "false");
    expect(title).toHaveClass("min-h-8", "w-full");
    const content = document.getElementById(title.getAttribute("aria-controls") ?? "");
    expect(content).toHaveAttribute("aria-labelledby", title.id);
    expect(content?.closest("h3, h4, h5")).toBeNull();

    await user.click(title);
    expect(onToggle).toHaveBeenLastCalledWith(true);
  });
});

describe("Notice", () => {
  it.each([
    ["info", "안내"],
    ["warn", "주의"],
  ] as const)("%s: 제목, 내용과 함께 '%s'라는 표시를 화면 낭독기에 알린다", (tone, mark) => {
    render(
      <Notice tone={tone} title="알림 제목">
        알림 내용
      </Notice>,
    );

    const notice = screen.getByRole("note");
    expect(notice).toHaveTextContent(`${mark}알림 제목알림 내용`);
    expect(screen.getByText(mark)).toHaveClass("sr-only");
    expect(notice.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("제목 없이 내용만 둘 수 있다", () => {
    render(<Notice tone="info">내용만</Notice>);

    expect(screen.getByRole("note")).toHaveTextContent("안내내용만");
  });
});

describe("ExternalLink", () => {
  it("새 탭에서 열고 원래 창에 접근하지 못하게 한다", () => {
    render(<ExternalLink href="https://example.org/law">법령 보기</ExternalLink>);

    const link = screen.getByRole("link", { name: "법령 보기" });
    expect(link).toHaveAttribute("href", "https://example.org/law");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it.each(["/quality/", "/graph/#id=1", "#section", "./oldmap/"])(
    "안의 주소(%s)를 넣으면 드러난다. 안의 화면은 InternalLink로 연다",
    (href) => {
      vi.spyOn(console, "error").mockImplementation(() => undefined);
      expect(() => render(<ExternalLink href={href}>링크</ExternalLink>)).toThrow("InternalLink");
    },
  );

  it("주소 앞이 //인 바깥 사이트는 받는다", () => {
    render(<ExternalLink href="//example.org/law">법령 보기</ExternalLink>);
    expect(screen.getByRole("link", { name: "법령 보기" })).toHaveAttribute("target", "_blank");
  });
});

describe("InternalLink", () => {
  it("같은 창에서 연다. 모양은 바깥 링크와 같다", () => {
    render(
      <>
        <InternalLink href="/quality/">자료 품질</InternalLink>
        <ExternalLink href="https://example.org/law">법령 보기</ExternalLink>
      </>,
    );

    const inside = screen.getByRole("link", { name: "자료 품질" });
    expect(inside).toHaveAttribute("href", "/quality/");
    expect(inside).not.toHaveAttribute("target");
    expect(inside.className).toBe(screen.getByRole("link", { name: "법령 보기" }).className);
  });
});

describe("Section", () => {
  it("h3 제목이 있는 묶음이다", () => {
    render(
      <Section heading="지형">
        <p>내용</p>
      </Section>,
    );

    expect(screen.getByRole("heading", { level: 3, name: "지형" })).toBeVisible();
    expect(screen.getByText("내용")).toBeVisible();
  });
});
