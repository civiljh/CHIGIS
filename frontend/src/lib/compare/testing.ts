/**
 * jsdom에는 `<dialog>`의 `showModal`과 `close`가 없다. 열림 표시와 close 이벤트만 흉내 낸다.
 * 초점 가두기와 Esc는 실제 브라우저의 일이라 여기서는 다루지 않는다(E2E에서 확인). 시험 파일에서만 가져다 쓴다.
 */
export function installDialogStub(): void {
  const prototype = window.HTMLDialogElement.prototype;
  if (typeof prototype.showModal === "function") return;
  prototype.showModal = function showModal(this: HTMLDialogElement) {
    this.setAttribute("open", "");
  };
  prototype.close = function close(this: HTMLDialogElement) {
    if (!this.hasAttribute("open")) return;
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };
}
