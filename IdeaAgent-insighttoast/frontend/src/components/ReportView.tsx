import ReactMarkdown from "react-markdown";
import { InsightCard } from "./InsightCard";
import type { ReportPayload } from "../types";

export function ReportView({ report }: { report: ReportPayload }) {
  return (
    <main className="participant-report">
      <div className="report-heading">
        <p className="eyebrow">已发布会后简报</p>
        <h1>{report.title}</h1>
        {report.published_at && <p>发布于 {new Date(report.published_at).toLocaleString()}</p>}
      </div>
      {report.cards.length > 0 && (
        <section>
          <h2>证据卡片</h2>
          <div className="card-grid">
            {report.cards.map((card) => (
              <InsightCard
                key={card.id}
                card={card}
                showQuote
                onCitation={(url) => window.open(url, "_blank", "noopener,noreferrer")}
              />
            ))}
          </div>
        </section>
      )}
      <section className="markdown-report">
        <ReactMarkdown
          components={{
            a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>,
          }}
        >
          {report.markdown}
        </ReactMarkdown>
      </section>
    </main>
  );
}
