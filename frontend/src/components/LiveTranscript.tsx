import { useEffect, useRef, useState } from "react";
import type { LiveTranscriptChunk } from "../types";

function timestamp(seconds: number) {
  const total = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}

export function LiveTranscript({ chunks, active = false, onSeek }: {
  chunks: LiveTranscriptChunk[];
  active?: boolean;
  onSeek?: (seconds: number) => void;
}) {
  const scroll = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const [showLatest, setShowLatest] = useState(false);
  useEffect(() => {
    if (following.current && active && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [chunks, active]);
  return <section className="live-transcript" aria-label="转写初稿">
    <header><div><h2>{active ? "同步转写" : "转写初稿"}</h2><p>人物区分与文本校正在会后处理时完成。</p></div>
      {active && showLatest && <button type="button" onClick={() => {
        following.current = true;
        setShowLatest(false);
        if (scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
      }}>回到最新</button>}</header>
    <div className="live-transcript__scroll" ref={scroll} onScroll={event => {
      const element = event.currentTarget;
      following.current = element.scrollHeight - element.scrollTop - element.clientHeight < 60;
      setShowLatest(!following.current);
    }}>
      {!chunks.length && <p className="transcript-placeholder">{active ? "正在接收语音，文字会稍后显示。" : "暂无转写文字，可在会后处理完整录音。"}</p>}
      {chunks.map((chunk, index) => <div className="live-transcript__chunk" key={index}>
        {onSeek ? <button type="button" className="text-button" onClick={() => onSeek(chunk.start_timestamp)} aria-label={`回听 ${timestamp(chunk.start_timestamp)}`}>{timestamp(chunk.start_timestamp)}</button>
          : <time>{timestamp(chunk.start_timestamp)}</time>}
        <p>{chunk.content}</p>
      </div>)}
    </div>
  </section>;
}
