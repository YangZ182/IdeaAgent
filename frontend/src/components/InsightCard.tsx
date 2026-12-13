// IdeaAgent implementation; interaction pattern informed by InsightToast.
import { CitationText } from "./CitationText";
import type { ReportCard } from "../types";

function timestamp(seconds: number) {
  const value = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(value / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
}

export function InsightCard({
  card,
  onShowQuote,
  onCitation,
  showQuote,
}: {
  card: ReportCard;
  onShowQuote?: () => void;
  onCitation?: (url: string) => void;
  showQuote?: boolean;
}) {
  const content = card.content.replace(
    /^(核心构思|学术定位|可行性|关键缺口|优先路径|结论|路线影响|仍缺|验证)[ \t]*·[ \t]*/gm,
    "\n\n#### $1\n\n",
  );

  return (
    <article className="insight-card">
      <div className="insight-card__topline">
        <span>{timestamp(card.quote.start_timestamp)}</span>
        {onShowQuote && (
          <button className="text-button" type="button" onClick={onShowQuote}>
            定位原话
          </button>
        )}
      </div>
      {card.title && <h3>{card.title}</h3>}
      <div className="insight-card__content">
        <CitationText content={content} documents={card.cited_documents} onCitation={onCitation} />
      </div>
      {showQuote && (
        <blockquote>
          <strong>{card.quote.speaker}</strong> · {timestamp(card.quote.start_timestamp)}
          <br />
          {card.quote.content}
        </blockquote>
      )}
    </article>
  );
}
