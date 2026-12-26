/**
 * `<head>`에서 화면을 그리기 전에 실행하는 짧은 스크립트. 한국어를 저장해 둔 사람에게 영어로 미리 그린 화면이
 * 번쩍이지 않게, 화면이 언어를 맞출 때까지 본문을 감춘다(app/globals.css). 떼지 못해도 1초 뒤에는 보인다.
 */
import { LANGUAGE_STORAGE_KEY } from "./language";

export const LANGUAGE_PENDING_ATTRIBUTE = "data-language-pending";

export const LANGUAGE_BOOT_SCRIPT = `try{if(localStorage.getItem("${LANGUAGE_STORAGE_KEY}")==="ko"){var d=document.documentElement;d.lang="ko";d.setAttribute("${LANGUAGE_PENDING_ATTRIBUTE}","");setTimeout(function(){d.removeAttribute("${LANGUAGE_PENDING_ATTRIBUTE}")},1000)}}catch(e){}`;
