import { useMemo } from "react";
import type { TranscriptChunk } from "../types";

export function usePlaybackCaption(chunks: TranscriptChunk[], currentTime: number, enabled: boolean) {
  return useMemo(() => {
    if (!enabled) return "";
    const active = chunks.find(chunk =>
      currentTime >= chunk.start_timestamp && currentTime < chunk.end_timestamp,
    );
    if (!active) return "";
    const words = active.content.trim().split(/\s+/).filter(Boolean);
    if (!words.length) return "";
    const duration = Math.max(active.end_timestamp - active.start_timestamp, 0.001);
    const elapsed = Math.min(Math.max(currentTime - active.start_timestamp, 0), duration);
    const shown = Math.max(1, Math.min(words.length, Math.ceil((elapsed / duration) * words.length)));
    return `${active.speaker}：${words.slice(0, shown).join(" ")}`;
  }, [chunks, currentTime, enabled]);
}
