import type { Metadata } from "next";
import { QualityScreen } from "@/components/quality/quality-screen";
import { qualityMessages } from "@/lib/quality/messages.ko";
import "./quality.css";

export const metadata: Metadata = {
  title: qualityMessages.documentTitle,
};

export default function QualityPage() {
  return <QualityScreen />;
}
