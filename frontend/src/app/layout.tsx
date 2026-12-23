import type { Metadata } from "next";
import type { ReactNode } from "react";
import "@fontsource/ibm-plex-sans-kr/400.css";
import "@fontsource/ibm-plex-sans-kr/500.css";
import "@fontsource/ibm-plex-sans-kr/600.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { messages } from "@/lib/messages.ko";

export const metadata: Metadata = {
  title: messages.app.documentTitle,
  description: messages.app.documentDescription,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
