// IdeaAgent implementation; interaction pattern informed by InsightToast.
import { useEffect, useRef } from "react";
import type { TranscriptChunk } from "../types";

function timestamp(seconds: number) {
  const value = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(value / 60)).padStart(2, "0")}:${String(value % 60).padStart(2, "0")}`;
}

export function TranscriptSidebar({
  chunks,
  selectedChunkIndex,
  onSelect,
}: {
  chunks: TranscriptChunk[];
  selectedChunkIndex: number | null;
  onSelect: (chunk: TranscriptChunk) => void;
}) {
  const elements = useRef(new Map<number, HTMLButtonElement>());

  useEffect(() => {
    if (selectedChunkIndex === null) return;
    elements.current.get(selectedChunkIndex)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [selectedChunkIndex]);

  return (
    <aside className="transcript-sidebar" aria-label="完整逐字稿">
      <div className="transcript-sidebar__header">
        <strong>完整逐字稿</strong>
        <span>本机保存</span>
      </div>
      <div className="transcript-sidebar__scroll">
        {chunks.map((chunk) => (
          <button
            type="button"
            className={`transcript-chunk${selectedChunkIndex === chunk.chunk_index ? " is-selected" : ""}`}
            key={chunk.chunk_index}
            ref={(element) => {
              if (element) elements.current.set(chunk.chunk_index, element);
              else elements.current.delete(chunk.chunk_index);
            }}
            onClick={() => onSelect(chunk)}
          >
            <span className="transcript-chunk__meta">
              <strong>{chunk.speaker}</strong>
              <time>{timestamp(chunk.start_timestamp)}</time>
            </span>
            <span>{chunk.content}</span>
          </button>
        ))}
      </div>
    </aside>
  );
}
