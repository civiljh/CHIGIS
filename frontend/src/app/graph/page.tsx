import type { Metadata } from "next";
import { GraphScreen } from "@/components/graph/graph-screen";
import { graphMessages } from "@/lib/graph/messages";

export const metadata: Metadata = {
  title: graphMessages.documentTitle,
};

export default function GraphPage() {
  return <GraphScreen />;
}
