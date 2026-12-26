import type { Metadata } from "next";
import { GeorefScreen } from "@/components/georef/georef-screen";
import { georefMessages } from "@/lib/georef/messages";

export const metadata: Metadata = {
  title: georefMessages.documentTitle,
};

export default function GeorefPage() {
  return <GeorefScreen />;
}
