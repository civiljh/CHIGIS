import { writeAddress } from "@/lib/graph/address";
import type { NodeRef } from "@/lib/graph/model";
import { NodeName } from "./node-name";
import { KindShape } from "./shape";

/** 그 항목을 고르는 글 안의 링크. 주소의 `#` 부분만 바꾼다. */
export function NodeLink({ node }: { node: NodeRef }) {
  return (
    <a
      href={writeAddress(node.id)}
      className="inline-flex min-h-8 min-w-0 items-center gap-1.5 text-ink underline decoration-ink-2 underline-offset-2 hover:decoration-ink"
    >
      <KindShape kind={node.kind} />
      <NodeName node={node} className="min-w-0 wrap-anywhere" />
    </a>
  );
}
