// IdeaAgent implementation; interaction pattern informed by InsightToast.
import ReactMarkdown from "react-markdown";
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

  const markdown = content.replace(new RegExp(citationSource, "g"), (_, documentId: string) => {
    const id = documentId.toLowerCase();
    return `[${numbers.get(id)}](#citation-${id})`;
  });

  return <ReactMarkdown components={{
    a: ({ href, children }) => {
      const id = href?.startsWith("#citation-") ? href.slice("#citation-".length) : "";
      if (!numbers.has(id)) return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
      const url = urls.get(id);
      return <button
        className="citation"
        type="button"
        disabled={!url}
        aria-label={`来源 ${numbers.get(id)}`}
        onClick={() => url && onCitation?.(url)}
      >{children}</button>;
    },
  }}>{markdown}</ReactMarkdown>;
}
