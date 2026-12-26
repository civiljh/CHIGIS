import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource/ibm-plex-sans-kr/400.css";
import "@fontsource/ibm-plex-sans-kr/500.css";
import "@fontsource/ibm-plex-sans-kr/600.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { LanguageSync } from "@/components/language-sync";
import { LANGUAGE_BOOT_SCRIPT } from "@/lib/i18n/boot";
import { INITIAL_LANGUAGE } from "@/lib/i18n/language";
import { messages } from "@/lib/messages";

export const metadata: Metadata = {
  title: messages.app.documentTitle,
  description: messages.app.documentDescription,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    // 저장해 둔 언어를 맞추기 전에 <head>의 스크립트가 <html>의 속성을 바꾸므로 그 차이는 알리지 않게 한다.
    <html lang={INITIAL_LANGUAGE} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: LANGUAGE_BOOT_SCRIPT }} />
      </head>
      <body>
        <LanguageSync />
        {children}
      </body>
    </html>
  );
}
