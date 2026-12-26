/** 지도 그림의 범례. 색만으로 뜻을 전하지 않도록 모양과 글을 함께 둔다. */
import type { ReactNode } from "react";
import { formatCount } from "@/lib/format";
import { shortDistance } from "@/lib/georef/format";
import { GRADE_COLORS, GRADES, gradeRange, type Grade } from "@/lib/georef/grades";
import { georefMessages as text } from "@/lib/georef/messages";
import { messages } from "@/lib/messages";

const meters = (value: number): string => messages.format.meters(formatCount(value));

function gradeLabel(grade: Grade): string {
  const { from, to } = gradeRange(grade);
  if (from === null) return text.legend.under(meters(to!));
  if (to === null) return text.legend.over(meters(from));
  return text.legend.between(formatCount(from), meters(to));
}

const INK = "var(--color-ink)";

function Icon({ children, width = 16 }: { children: ReactNode; width?: number }) {
  return (
    <svg aria-hidden="true" viewBox={`0 0 ${width} 16`} width={width} height="16" className="shrink-0">
      {children}
    </svg>
  );
}

function Row({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <li className="flex min-h-6 items-center gap-2">
      {icon}
      <span className="min-w-0">{children}</span>
    </li>
  );
}

const Group = ({ label, children }: { label?: string; children: ReactNode }) => (
  <div>
    {label ? <p className="m-0 text-[13px] text-ink-2">{label}</p> : null}
    <ul className="m-0 flex list-none flex-wrap gap-x-3 p-0 text-[13px]">{children}</ul>
  </div>
);

interface LegendProps {
  arrows: boolean;
  grid: boolean;
  errorMap: boolean;
  summits: boolean;
  /** 고치는 중 */
  points: boolean;
  unknownBeyondM: number;
}

export function Legend({ arrows, grid, errorMap, summits, points, unknownBeyondM }: LegendProps) {
  return (
    <section aria-label={text.legend.heading} className="mt-2 flex flex-col gap-1.5 border-t border-line pt-2">
      <Group>
        {arrows ? (
          <Row
            icon={
              <Icon width={22}>
                <path d="M2 8h17M13 3.5 19 8l-6 4.5" fill="none" stroke={INK} strokeWidth="1.8" strokeLinecap="round" />
              </Icon>
            }
          >
            {text.legend.arrows}
          </Row>
        ) : null}
        {grid ? (
          <Row
            icon={
              <Icon width={22}>
                <path d="M2 8h18" stroke="var(--color-accent)" strokeWidth="2" strokeDasharray="4 3" />
              </Icon>
            }
          >
            {text.legend.grid}
          </Row>
        ) : null}
      </Group>
      {errorMap || summits ? (
        <Group
          label={
            errorMap && summits ? text.legend.bothGrades : errorMap ? text.legend.errorGrades : text.legend.summitGrades
          }
        >
          {GRADES.map((grade) => (
            <Row
              key={grade}
              icon={
                <span
                  aria-hidden="true"
                  className="size-3.5 shrink-0 rounded-[2px] border border-line"
                  style={{ backgroundColor: GRADE_COLORS[grade] }}
                />
              }
            >
              {gradeLabel(grade)}
            </Row>
          ))}
          {errorMap ? (
            <Row icon={<span aria-hidden="true" className="size-3.5 shrink-0 border border-dashed border-ink" />}>
              {text.legend.unknown(shortDistance(unknownBeyondM))}
            </Row>
          ) : null}
        </Group>
      ) : null}
      {summits ? (
        <Group label={text.legend.summits}>
          <Row
            icon={
              <Icon>
                <circle cx="8" cy="8" r="6" fill="#6c822b" stroke={INK} strokeWidth="1" />
              </Icon>
            }
          >
            {text.legend.summitClear}
          </Row>
          <Row
            icon={
              <Icon>
                <circle cx="8" cy="8" r="5" fill="var(--color-surface)" stroke="#6c822b" strokeWidth="3" />
              </Icon>
            }
          >
            {text.legend.summitOther}
          </Row>
          <li className="basis-full text-ink-2">{text.legend.summitColor}</li>
        </Group>
      ) : null}
      {points ? (
        <Group label={text.legend.points}>
          <Row
            icon={
              <Icon>
                <circle cx="8" cy="8" r="4.5" fill={INK} />
              </Icon>
            }
          >
            {text.legend.pointAuto}
          </Row>
          <Row
            icon={
              <Icon>
                <rect x="4" y="4" width="8" height="8" fill="var(--color-accent)" />
              </Icon>
            }
          >
            {text.legend.pointMoved}
          </Row>
          <Row
            icon={
              <Icon>
                <path d="M8 2.5 13.5 12h-11Z" fill="var(--color-accent)" />
              </Icon>
            }
          >
            {text.legend.pointAdded}
          </Row>
          <Row
            icon={
              <Icon>
                <circle cx="8" cy="8" r="4" fill="var(--color-surface)" stroke="var(--color-ink-2)" strokeWidth="1.8" />
              </Icon>
            }
          >
            {text.legend.pointOff}
          </Row>
        </Group>
      ) : null}
    </section>
  );
}
