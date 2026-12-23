import type { Metadata } from "next";
import { ReportScreen } from "@/components/report/report-screen";
import { reportMessages } from "@/lib/report/messages.ko";
import "./report.css";

// 만든 날짜는 화면에서 붙인다. 문서 제목은 PDF의 기본 파일 이름이 된다.
export const metadata: Metadata = {
  title: reportMessages.documentName,
};

export default function ReportPage() {
  return <ReportScreen />;
}
