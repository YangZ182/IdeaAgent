export interface CitedDocument {
  document_id: string;
  source_url: string | null;
}

export interface ReportCard {
  id: string;
  type: "text";
  title?: string;
  content: string;
  cited_documents: CitedDocument[];
  source_chunk_index: number;
  quote: {
    speaker: string;
    content: string;
    start_timestamp: number;
    end_timestamp: number;
  };
}

export interface ReportPayload {
  meeting_id: string;
  title: string;
  published_at: string | null;
  idea: string | null;
  ideas?: { idea_id: string; title: string; idea: string | null; status: "ready" | "empty" | "failed";
    error?: string; evidence_ids?: number[] }[];
  markdown: string;
  cards: ReportCard[];
}

export interface TranscriptChunk {
  chunk_index: number;
  content: string;
  speaker: string;
  start_timestamp: number;
  end_timestamp: number;
  duration_seconds: number;
  events: unknown[];
}

export interface LiveTranscriptChunk {
  content: string;
  start_timestamp: number;
  end_timestamp: number;
}

export interface Meeting {
  id: string;
  title: string;
  original_name: string;
  source_type: "recording" | "sample" | "upload" | "";
  status: "recording" | "finalizing" | "recorded" | "processing" | "running" | "waiting_user" | "draft" | "published" | "error" | "retryable";
  message: string;
  created_at: string;
  published_at: string | null;
  transcript?: TranscriptChunk[];
  live_transcript?: LiveTranscriptChunk[];
  audio_ready?: boolean;
  report?: ReportPayload;
  stale: boolean;
  revision: number;
  speakers?: MeetingSpeaker[];
  history?: HistoryUse[];
  excluded_history?: string[];
  clarification_batch_id?: string | null;
  questions?: { idea_ids?: string[]; idea_titles?: string[]; id: number; question: string; reason: string; attempts: number; defaulted: boolean }[];
}

export interface Person {
  id: string;
  name: string;
  is_self: boolean;
  meeting_count: number;
}

export interface MeetingSpeaker {
  label: string;
  person_id: string | null;
  name: string | null;
  method: string;
  score: number | null;
}

export interface HistoryUse {
  source_id: string;
  title: string;
  created_at: string;
  source_version: number;
  selected: boolean;
  summary: string;
}

