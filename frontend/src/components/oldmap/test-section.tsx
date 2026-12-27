/** "얼마나 맞나": 시험 칸에서 AI가 읽은 라벨과 같은 비율, 견줄 기준, 확실함 단계. 펼치면 혼동표와 기호의 표 */
import { useId, useState } from "react";
import { PANEL } from "@/components/graph/panel";
import { Disclosure } from "@/components/ui";
import type { OldmapResult, Share } from "@/lib/api/oldmap";
import { count, exactShare } from "@/lib/oldmap/format";
import { oldmapMessages as text } from "@/lib/oldmap/messages";
import { Server } from "./server-text";

const TABLE = "mt-1 w-full border-collapse text-[13px]";
const HEAD = "py-1 pr-2 text-left align-bottom font-normal text-ink-2";
const CELL = "border-t border-line py-1 pr-2 align-top tabular-nums";
const NAME = `${CELL} text-left font-normal`;

const shareText = (share: Share): string => {
  const { value, range } = exactShare(share);
  return `${value} (${range})`;
};

function Matrix({ result }: { result: OldmapResult }) {
  return (
    <>
      {/* 설명은 옆으로 미는 상자 밖에 둔다. 안에 두면 표의 너비를 따라 잘려 보인다. */}
      <p className="m-0 mb-0.5 text-[13px] text-ink-2">{text.test.matrixCaption}</p>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={text.test.matrix}>
        <table className={TABLE}>
          <caption className="sr-only">{text.test.matrixCaption}</caption>
          <thead>
            <tr>
              <th scope="col" className={HEAD}>
                {text.test.matrixCorner}
              </th>
              {result.classes.map((item) => (
                <th key={item.id} scope="col" className={HEAD}>
                  <Server>{item.name}</Server>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {result.classes.map((item, row) => (
              <tr key={item.id}>
                <th scope="row" className={NAME}>
                  <Server>{item.name}</Server>
                </th>
                {result.classes.map((column, index) => (
                  <td key={column.id} className={`${CELL} ${row === index ? "font-semibold" : ""}`}>
                    {count(result.test.matrix[row]![index]!)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Symbols({ result }: { result: OldmapResult }) {
  return (
    <>
      <p className="m-0 text-[13px] text-ink-2">{text.test.symbolsNote}</p>
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={text.test.symbols}>
        <table className={TABLE}>
          <thead>
            <tr>
              <th scope="col" className={HEAD}>
                {text.test.symbol}
              </th>
              <th scope="col" className={HEAD}>
                {text.test.labels}
              </th>
              <th scope="col" className={HEAD}>
                {text.test.precision}
              </th>
              <th scope="col" className={HEAD}>
                {text.test.recall}
              </th>
              <th scope="col" className={HEAD}>
                {text.test.dots}
              </th>
            </tr>
          </thead>
          <tbody>
            {result.symbols.map((item) => (
              <tr key={item.id}>
                <th scope="row" className={NAME}>
                  <Server>{item.name}</Server>
                </th>
                <td className={CELL}>{count(item.labels)}</td>
                {item.precision && item.recall ? (
                  <>
                    <td className={CELL}>{shareText(item.precision)}</td>
                    <td className={CELL}>{shareText(item.recall)}</td>
                  </>
                ) : (
                  <td colSpan={2} className={CELL}>
                    {text.test.tooFew}
                  </td>
                )}
                <td className={CELL}>{item.shown ? text.test.dotsShown : text.test.dotsHidden}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function TestSection({ result }: { result: OldmapResult }) {
  const headingId = useId();
  const matrixId = useId();
  const symbolsId = useId();
  const [matrixOpen, setMatrixOpen] = useState(false);
  const [symbolsOpen, setSymbolsOpen] = useState(false);
  const { test, labels } = result;
  const known = exactShare(test.known.share);
  const sure = exactShare(test.sure.share);
  const methods = [
    [text.test.thisMethod, test.known.share],
    [text.test.terrainOnly, test.terrain_only],
    [text.test.mostCommon, test.most_common],
  ] as const;

  return (
    <section aria-labelledby={headingId} className={PANEL}>
      <h2 id={headingId} className="m-0 text-[15px] font-semibold">
        {text.test.heading}
      </h2>
      <p className="m-0 mt-1">
        {text.test.summary(count(test.known.cells), count(test.known.matched), known.value, known.range)}
      </p>
      <p className="m-0 mt-1 text-[13px] text-ink-2">
        {text.test.unread(count(labels.test_cells), count(test.unread))}{" "}
        {text.test.sure(count(test.sure.cells), count(test.sure.matched), sure.value, sure.range)}
      </p>

      <table className={`${TABLE} mt-2`}>
        <caption className="pb-0.5 text-left font-medium">{text.test.baselines}</caption>
        <thead>
          <tr>
            <th scope="col" className={HEAD}>
              {text.test.method}
            </th>
            <th scope="col" className={HEAD}>
              {text.test.same}
            </th>
          </tr>
        </thead>
        <tbody>
          {methods.map(([name, share]) => (
            <tr key={name}>
              <th scope="row" className={NAME}>
                {name}
              </th>
              <td className={CELL}>{shareText(share)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <table className={`${TABLE} mt-2`}>
        <caption className="pb-0.5 text-left font-medium">{text.test.levels}</caption>
        <thead>
          <tr>
            {[text.test.level, text.test.matched, text.test.total].map((name) => (
              <th key={name} scope="col" className={HEAD}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {test.levels.map((item) => (
            <tr key={item.level}>
              <th scope="row" className={NAME}>
                <Server>{item.name}</Server>
              </th>
              <td className={CELL}>{count(item.matched)}</td>
              <td className={CELL}>{count(item.cells)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="mt-2 border-t border-line">
        <Disclosure id={matrixId} title={text.test.matrix} open={matrixOpen} onToggle={setMatrixOpen} headingLevel={3}>
          <Matrix result={result} />
        </Disclosure>
        <Disclosure id={symbolsId} title={text.test.symbols} open={symbolsOpen} onToggle={setSymbolsOpen} headingLevel={3}>
          <Symbols result={result} />
        </Disclosure>
      </div>
    </section>
  );
}
