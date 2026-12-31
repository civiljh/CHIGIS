import type { Metadata } from "next";
import { AlternativesScreen } from "@/components/alternatives/alternatives-screen";
import { alternativeMessages } from "@/lib/alternatives/messages";
import "./alternatives.css";

export const metadata: Metadata = {
  title: alternativeMessages.documentTitle,
};

export default function AlternativesPage() {
  return <AlternativesScreen />;
}
