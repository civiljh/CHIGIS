/** 문서 모양의 작은 조각. 패널의 `Section`은 h3라서 문서의 묶음(h2)은 따로 둔다. */
import { useId, type ReactNode } from "react";

export function ReportSection({ heading, children }: { heading: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="mt-5">
      <h2 id={headingId} className="m-0 mb-1.5 border-b border-ink-2 pb-0.5 text-[15px] font-semibold">
        {heading}
      </h2>
      {children}
    </section>
  );
}

export function SubHeading({ children }: { children: ReactNode }) {
  return <h3 className="mb-1 mt-3 text-[14px] font-semibold">{children}</h3>;
}

export function Note({ children, lead = false }: { children: ReactNode; lead?: boolean }) {
  // `lead`는 바로 아래 내용과 떨어지면 안 되는 안내 줄이다.
  return <p className={`m-0 mt-1 text-[13px] text-ink-2 ${lead ? "report-lead" : ""}`}>{children}</p>;
}

/** 이름과 값을 한 줄씩 */
export function Rows({ rows }: { rows: readonly (readonly [term: string, value: ReactNode])[] }) {
  return (
    <dl className="m-0">
      {rows.map(([term, value]) => (
        <div key={term} className="report-keep flex justify-between gap-3 border-b border-line py-1">
          <dt className="shrink-0 text-ink-2">{term}</dt>
          <dd className="m-0 min-w-0 text-right tabular-nums wrap-anywhere">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 첫 칸이 줄 제목인 표. 숫자 칸은 오른쪽에 맞춘다. 표 머리는 쪽이 넘어가면 다시 나온다. */
export function DataTable({
  caption,
  headers,
  rows,
}: {
  caption: string;
  headers: readonly string[];
  rows: readonly (readonly [key: string, title: ReactNode, ...cells: ReactNode[]])[];
}) {
  return (
    <table className="report-keep mt-2 w-full border-collapse text-[13px]">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          {headers.map((header, index) => (
            <th
              key={header}
              scope="col"
              className={`border-b border-ink-2 py-1 align-bottom font-medium text-ink-2 ${index === 0 ? "text-left" : "pl-2 text-right"}`}
            >
              {header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([key, title, ...cells]) => (
          <tr key={key} className="report-keep">
            <th scope="row" className="border-b border-line py-1 text-left font-normal">
              {title}
            </th>
            {cells.map((cell, index) => (
              <td key={headers[index + 1]} className="border-b border-line py-1 pl-2 text-right tabular-nums">
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
