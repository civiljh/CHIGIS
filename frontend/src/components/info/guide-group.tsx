import { InternalLink } from "@/components/ui";
import { useLanguage } from "@/lib/i18n/language";
import { infoMessages } from "@/lib/info/messages";
import { infoKo } from "@/lib/info/messages.ko";
import { messages } from "@/lib/messages";
import { useScreens } from "@/lib/screens/use-screens";
import { ENGLISH_NOTES } from "@/lib/zone/english-notes";
import { InfoItem } from "./info-item";

/** 용어 설명. 영어 화면에서는 영어 용어 뒤에 한국어 원래 말을 괄호로 붙인다. */
function TermList() {
  const english = useLanguage() === "en";

  return (
    <>
      <dl className="m-0 space-y-2">
        {infoMessages.guide.terms.map((item, index) => (
          <div key={item.term}>
            <dt className="font-medium">
              {item.term}
              {english ? (
                <>
                  {" "}
                  (<span lang="ko">{infoKo.guide.terms[index]!.term}</span>)
                </>
              ) : null}
            </dt>
            <dd className="m-0 text-ink-2">{item.meaning}</dd>
          </div>
        ))}
      </dl>
      {english ? <p className="m-0 mt-2 text-[13px] text-ink-2">{ENGLISH_NOTES.terms}</p> : null}
    </>
  );
}

/** "안내": CHIGIS가 하는 일, 쓰는 방법, 세 가지 지표, 용어, 더 살펴볼 화면 */
export function GuideGroup() {
  const info = messages.info;
  const text = infoMessages.guide;
  const screens = useScreens();

  return (
    <>
      <InfoItem title={info.purpose.heading}>
        <p className="m-0 mb-1 text-[13px] text-ink-2">{info.purpose.status}</p>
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
        {/* 네 번째 지표로 보이지 않게 지표 목록 밖의 한 단락으로 둔다. */}
        <p className="m-0 mt-3 border-t border-line pt-2">
          <span className="block font-medium">{info.metrics.part.name}</span>
          <span className="text-ink-2">{info.metrics.part.meaning}</span>
        </p>
      </InfoItem>
      <InfoItem title={text.termsHeading}>
        <TermList />
      </InfoItem>
      {/* 다른 화면의 목록은 "다른 화면" 메뉴와 같다(lib/screens). */}
      <InfoItem title={text.moreHeading}>
        <ul className="m-0 list-disc space-y-1 pl-5">
          {screens.map((item) => (
            <li key={item.href}>
              <InternalLink href={item.href}>{item.text.name}</InternalLink>
            </li>
          ))}
        </ul>
      </InfoItem>
    </>
  );
}
