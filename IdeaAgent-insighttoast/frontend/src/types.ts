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

export interface Meeting {
  id: string;
  title: string;
  original_name: string;
  status: "processing" | "waiting_user" | "draft" | "published" | "error";
  message: string;
  created_at: string;
  published_at: string | null;
  transcript?: TranscriptChunk[];
  report?: ReportPayload;
  stale: boolean;
  revision: number;
  speakers?: MeetingSpeaker[];
  history?: HistoryUse[];
  excluded_history?: string[];
  questions?: { id: number; question: string; reason: string; attempts: number; defaulted: boolean }[];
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

export interface Grant {
  id: string;
  meeting_id: string;
  participant_name: string;
  created_at: string;
  expires_at: string | null;
  revoked_at: string | null;
}
