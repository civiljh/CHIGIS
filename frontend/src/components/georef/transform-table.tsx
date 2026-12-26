/**
 * 일곱 변환의 중앙값·90%·RMSE 표. "변환 비교"(결과 파일)와 "다시 계산"(고친 기준점)이 함께 쓴다.
 * 잴 수 없는 값은 0으로 두지 않고 까닭을 적는다.
 */
import type { GeorefStats, TransformId } from "@/lib/api/georef";
import { oneDecimal } from "@/lib/georef/format";
import { georefMessages as text } from "@/lib/georef/messages";
import type { Language } from "@/lib/i18n/language";
import { foreignLang } from "@/components/zone/server-text";

export interface TransformRow {
  id: TransformId;
  name: string;
  /** null이면 `note`를 적는다. */
  stats: GeorefStats | null;
  note: string;
  /** 이름 옆의 표시(글자) */
  marks: readonly string[];
}

const CELL = "border-t border-line py-1 pl-2 text-right tabular-nums";

interface TransformTableProps {
  caption: string;
  rows: readonly TransformRow[];
  language: Language;
}

export function TransformTable({ caption, rows, language }: TransformTableProps) {
  return (
    <table className="mt-2 w-full border-collapse text-[13px]">
      <caption className="pb-1 text-left font-medium">{caption}</caption>
      <thead>
        <tr>
          <th scope="col" className="py-1 text-left font-normal text-ink-2">
            {text.transforms.transform}
          </th>
          {[text.transforms.median, text.transforms.p90, text.transforms.rmse].map((label) => (
            <th key={label} scope="col" className="py-1 pl-2 text-right font-normal text-ink-2">
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <th scope="row" className="border-t border-line py-1 text-left font-normal">
              <span lang={foreignLang(row.name, language)}>{row.name}</span>
              {row.marks.map((mark) => (
                <span key={mark} className="ml-1 inline-block rounded-[3px] bg-accent-soft px-1 text-accent">
                  {mark}
                </span>
              ))}
            </th>
            {row.stats ? (
              <>
                <td className={CELL}>{oneDecimal(row.stats.median_m)}</td>
                <td className={CELL}>{oneDecimal(row.stats.p90_m)}</td>
                <td className={CELL}>{oneDecimal(row.stats.rmse_m)}</td>
              </>
            ) : (
              <td colSpan={3} className="border-t border-line py-1 pl-2 text-right text-ink-2" lang={foreignLang(row.note, language)}>
                {row.note}
              </td>
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
