// Adapted from InsightToast parseCitations.tsx, MIT License.
import type { ReactNode } from "react";
import type { CitedDocument } from "../types";

const citationSource = "\\[([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\\]";

export function CitationText({
  content,
  documents,
  onCitation,
}: {
  content: string;
  documents: CitedDocument[];
  onCitation?: (url: string) => void;
}) {
  const urls = new Map(documents.map((document) => [document.document_id.toLowerCase(), document.source_url]));
  const numbers = new Map<string, number>();
  for (const match of content.matchAll(new RegExp(citationSource, "g"))) {
    const id = match[1].toLowerCase();
    if (!numbers.has(id)) numbers.set(id, numbers.size + 1);
  }

  const nodes: ReactNode[] = [];
  let last = 0;
  let key = 0;
  const citationPattern = new RegExp(citationSource, "g");
  let match: RegExpExecArray | null;
  while ((match = citationPattern.exec(content)) !== null) {
    if (match.index > last) nodes.push(content.slice(last, match.index));
    const id = match[1].toLowerCase();
    const url = urls.get(id);
    nodes.push(
      <button
        className="citation"
        type="button"
        key={`${id}-${key++}`}
        disabled={!url}
        aria-label={`来源 ${numbers.get(id)}`}
        onClick={() => url && onCitation?.(url)}
      >
        {numbers.get(id)}
      </button>,
    );
    last = match.index + match[0].length;
  }
  if (last < content.length) nodes.push(content.slice(last));
  return <>{nodes}</>;
}
