const FONT_FAMILY = '"IBM Plex Sans KR"';
const WEIGHTS = [400, 500, 600];

/**
 * 인쇄에 쓸 글꼴과 그림을 준비한다. 글꼴은 글자 묶음별로 나눠 받는데, 인쇄에만 보이는 글(쪽마다
 * 나오는 머리글, 작성자 의견)의 묶음은 화면에서 쓰지 않아 저절로 받지 않는다.
 */
export async function prepareForPrint(root: HTMLElement): Promise<void> {
  const fonts: FontFaceSet | undefined = document.fonts;
  if (fonts) {
    const text = root.textContent ?? "";
    // 글꼴을 받지 못해도 대체 글꼴로 인쇄한다.
    await Promise.allSettled(WEIGHTS.map((weight) => fonts.load(`${weight} 14px ${FONT_FAMILY}`, text)));
    await fonts.ready;
  }
  await Promise.all(Array.from(root.querySelectorAll("img"), (image) => image.decode?.().catch(() => undefined)));
}
