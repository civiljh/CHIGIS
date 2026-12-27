/**
 * "시 전체": 무작위 칸의 라벨로 잰 옛 쓰임의 비율과, 그때의 땅이 지금 무엇이 되었는지. 지도에서 센 수가 아니다.
 * 막대는 장식이고 같은 값을 표의 글로 읽는다.
 */
import { useId } from "react";
import { PANEL } from "@/components/graph/panel";
import type { ClassId, OldmapResult, Share } from "@/lib/api/oldmap";
import { CLASS_COLORS, COVER_COLORS } from "@/lib/oldmap/colors";
import { count, wholeShare } from "@/lib/oldmap/format";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import { Server } from "./server-text";
import { Swatch } from "./swatch";

/** 0–100의 막대와 90% 범위의 선 */
function Bar({ color, value, share: [, low, high] }: { color: string; value: number; share: Share }) {
  return (
    <span aria-hidden="true" data-bar="" className="relative mt-0.5 block h-3 w-full bg-surface-2">
      <span className="absolute inset-y-0 left-0" style={{ width: `${value}%`, backgroundColor: color }} />
      <span
        data-range=""
        className="absolute top-1/2 h-1.5 -translate-y-1/2 border-x border-ink"
        style={{ left: `${low}%`, width: `${high - low}%` }}
      >
        <span className="absolute inset-x-0 top-1/2 block h-px bg-ink" />
      </span>
    </span>
  );
}

interface ShareRow {
  key: string;
  name: string;
  color: string;
  cells: number;
  share: Share;
}

function ShareTable({ caption, column, rows, total }: { caption: string; column: string; rows: readonly ShareRow[]; total: number }) {
  return (
    <table className="mt-2 w-full table-fixed border-collapse text-[13px]">
      <caption className="pb-0.5 text-left font-medium">{caption}</caption>
      <thead>
        <tr className="text-ink-2">
          <th scope="col" className="w-2/5 py-1 pr-2 text-left font-normal">
            {column}
          </th>
          <th scope="col" className="py-1 text-left font-normal">
            {text.city.share}
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const { value, range } = wholeShare(row.cells, total, row.share);
          return (
            <tr key={row.key}>
              <th scope="row" className="border-t border-line py-1 pr-2 text-left align-top font-normal">
                <span className="flex items-start gap-1.5">
                  <span className="mt-0.5">
                    <Swatch color={row.color} />
                  </span>
                  <span className="min-w-0">
                    <Server>{row.name}</Server>
                  </span>
                </span>
              </th>
              <td className="border-t border-line py-1 align-top tabular-nums">
                {value} ({range})
                <Bar color={row.color} value={(row.cells * 100) / total} share={row.share} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function CitySection({ result }: { result: OldmapResult }) {
  const headingId = useId();
  const { sample } = result;
  const className = (id: ClassId): string => result.classes.find((item) => item.id === id)!.name;
  const coverName = (id: string): string => result.covers.find((item) => item.id === id)!.name;
  // 칸이 많은 옛 쓰임부터
  const became = [...sample.now].sort((a, b) => b.cells - a.cells);

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.city.heading}
      </h2>
      <p className="m-0 mt-1">{text.city.intro(count(sample.cells))}</p>
      <p className="m-0 mt-1 text-[13px] text-ink-2">
        {text.city.basis(count(sample.read))} {text.city.ambiguous(count(sample.ambiguous))}
      </p>
      <ShareTable
        caption={text.city.oldCaption}
        column={text.city.use}
        total={sample.read}
        rows={[...sample.old]
          .sort((a, b) => b.cells - a.cells)
          .map((item) => ({ key: item.class, name: className(item.class), color: CLASS_COLORS[item.class], cells: item.cells, share: item.share }))}
      />

      <h3 className="m-0 mt-3 text-[14px] font-semibold">{text.city.became}</h3>
      <p className="m-0 mt-1 text-[13px] text-ink-2">{text.city.becameNote}</p>
      {became.map((item) => {
        const caption = text.city.becameCaption(className(item.class), count(item.cells));
        const rows = item.to.flatMap((to) =>
          to.share
            ? [{ key: to.cover, name: coverName(to.cover), color: COVER_COLORS[to.cover], cells: to.cells, share: to.share }]
            : [],
        );
        // 서버가 비율을 비운 옛 쓰임(칸이 30곳보다 적음)은 칸 수만 적는다.
        if (rows.length < item.to.length) {
          return (
            <p key={item.class} className="m-0 mt-2 text-[13px]" data-counts-only={item.class}>
              <span className="font-medium">{caption}</span>
              <span className="block tabular-nums">
                {item.to.map((to, index) => (
                  <span key={to.cover}>
                    {index > 0 ? ", " : ""}
                    <Server>{coverName(to.cover)}</Server> {text.legend.cells(count(to.cells))}
                  </span>
                ))}
              </span>
            </p>
          );
        }
        return <ShareTable key={item.class} caption={caption} column={text.city.nowUse} total={item.cells} rows={rows} />;
      })}
    </section>
  );
}
