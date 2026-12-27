import type { Metadata } from "next";
import { OldmapScreen } from "@/components/oldmap/oldmap-screen";
import { oldmapMessages } from "@/lib/oldmap/messages";

export const metadata: Metadata = {
  title: oldmapMessages.documentTitle,
};

export default function OldmapPage() {
  return <OldmapScreen />;
}
