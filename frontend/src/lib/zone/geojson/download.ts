/** 만든 글을 `<a download>`로 받는다. 만든 주소는 바로 지운다. */
export function downloadFile(text: string, fileName: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  // 누른 것을 처리하기 전에 지우지 않도록 다음 차례에 지운다.
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
