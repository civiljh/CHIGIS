import { InternalLink } from "@/components/ui";
import { showsFeature, useFeature } from "@/lib/features/use-feature";
import { graphMessages } from "@/lib/graph/messages";
import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";
import { oldmapMessages } from "@/lib/oldmap/messages";
import { InfoItem } from "./info-item";

/** "안내": CHIGIS가 하는 일, 쓰는 방법, 세 가지 지표, 더 살펴볼 화면 */
export function GuideGroup() {
  const info = messages.info;
  const text = infoMessages.guide;
  const graph = useFeature("graph");
  const oldmap = useFeature("oldmap");

  return (
    <>
      <InfoItem title={info.purpose.heading}>
        {info.purpose.body.map((paragraph) => (
          <p key={paragraph} className="m-0 mb-2 last:mb-0">
            {paragraph}
          </p>
        ))}
      </InfoItem>
      <InfoItem title={text.usageHeading}>
        <ul className="m-0 list-disc space-y-1 pl-5">
          {text.usage.map((step) => (
            <li key={step}>{step}</li>
          ))}
        </ul>
      </InfoItem>
      <InfoItem title={info.metrics.heading}>
        <p className="m-0 mb-2">{info.metrics.intro}</p>
        <dl className="m-0 space-y-2">
          {info.metrics.items.map((item) => (
            <div key={item.name}>
              <dt className="font-medium">{item.name}</dt>
              <dd className="m-0 text-ink-2">{item.meaning}</dd>
            </div>
          ))}
        </dl>
      </InfoItem>
      {/* 다른 화면으로 가는 링크는 이 목록 하나에 모은다. */}
      <InfoItem title={text.moreHeading}>
        <ul className="m-0 list-disc space-y-1 pl-5">
          {showsFeature(graph) ? (
            <li>
              <InternalLink href="/graph/">{graphMessages.infoLink}</InternalLink>
            </li>
          ) : null}
          {showsFeature(oldmap) ? (
            <li>
              <InternalLink href="/oldmap/">{oldmapMessages.link}</InternalLink>
            </li>
          ) : null}
          <li>
            <InternalLink href="/quality/">{text.quality}</InternalLink>
          </li>
        </ul>
      </InfoItem>
    </>
  );
}
