import { useEffect, useRef, useState } from "react";
import { api, jsonRequest } from "../api";
import type { LiveTranscriptChunk } from "../types";

export interface RecordingSession {
  id: string;
  title: string;
  startedAt: number;
  phase: "recording" | "saving" | "failed";
  chunks: LiveTranscriptChunk[];
  notice: string;
  downloadUrl?: string;
}

export function useLiveRecording(onCreated: (id: string) => void, onSaved: (id: string) => void) {
  const [session, setSession] = useState<RecordingSession | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const socket = useRef<WebSocket | null>(null);
  const pending = useRef<{ id: string; file: File } | null>(null);
  const downloadUrl = useRef<string | null>(null);
  const stopping = useRef(false);
  const saving = useRef(false);
  const startGuard = useRef(false);

  useEffect(() => () => {
    if (recorder.current) {
      recorder.current.onstop = null;
      recorder.current.ondataavailable = null;
      if (recorder.current.state !== "inactive") recorder.current.stop();
    }
    stream.current?.getTracks().forEach(track => track.stop());
    socket.current?.close();
    if (downloadUrl.current) URL.revokeObjectURL(downloadUrl.current);
  }, []);

  useEffect(() => {
    if (!session && !starting) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [session, starting]);

  const save = async () => {
    if (!pending.current || saving.current) return;
    const { id, file } = pending.current;
    saving.current = true;
    setError("");
    setSession(current => current && { ...current, phase: "saving" });
    try {
      const data = new FormData();
      data.append("file", file);
      await api(`/api/organizer/recordings/${id}/finish`, { method: "POST", body: data });
      pending.current = null;
      socket.current?.close();
      if (downloadUrl.current) URL.revokeObjectURL(downloadUrl.current);
      downloadUrl.current = null;
      setSession(null);
      onSaved(id);
    } catch (reason) {
      setError(`保存失败：${reason instanceof Error ? reason.message : String(reason)}。录音仍保留在本页，请重试或下载。`);
      setSession(current => current && { ...current, phase: "failed", downloadUrl: downloadUrl.current || undefined });
    } finally {
      saving.current = false;
    }
  };

  const stop = () => {
    if (recorder.current?.state === "recording") {
      stopping.current = true;
      recorder.current.stop();
    }
  };

  const start = async (title: string) => {
    if (startGuard.current || recorder.current || pending.current) return;
    startGuard.current = true;
    setStarting(true);
    setError("");
    stopping.current = false;
    let createdId: string | null = null;
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined"
          || !MediaRecorder.isTypeSupported("audio/webm;codecs=opus")) {
        throw new Error("请在本机 localhost 页面使用 Chrome 或 Edge 录音。");
      }
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
      const created = await api<{ meeting_id: string }>("/api/organizer/recordings", jsonRequest("POST", { title }));
      createdId = created.meeting_id;
      const active = new MediaRecorder(stream.current, { mimeType: "audio/webm;codecs=opus", audioBitsPerSecond: 64000 });
      const chunks: Blob[] = [];
      let bytes = 0;
      const ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}/api/organizer/recordings/${created.meeting_id}`);
      socket.current = ws;
      const pauseTranscription = (notice: string) => {
        setSession(current => current?.id === created.meeting_id ? { ...current, notice } : current);
        ws.close();
      };
      ws.onopen = () => { chunks.forEach(chunk => ws.send(chunk)); };
      ws.onmessage = event => {
        try {
          const data = JSON.parse(event.data) as { type: string; chunks?: LiveTranscriptChunk[]; message?: string };
          if (data.type === "transcript" && data.chunks) {
            const next = data.chunks;
            setSession(current => current?.id === created.meeting_id ? { ...current, chunks: next, notice: "" } : current);
          } else if (data.type === "error") {
            pauseTranscription(`${data.message || "同步转写暂不可用"}；录音继续，会后可处理完整音频。`);
          }
        } catch {
          pauseTranscription("同步转写数据异常；录音继续，会后可处理完整音频。");
        }
      };
      ws.onerror = () => pauseTranscription("同步转写连接失败；录音继续，会后可处理完整音频。");
      ws.onclose = () => {
        if (!stopping.current) setSession(current => current?.id === created.meeting_id ? { ...current, notice: current.notice || "同步转写连接已断开；录音继续，会后可处理完整音频。" } : current);
      };
      active.ondataavailable = event => {
        if (!event.data.size) return;
        chunks.push(event.data);
        bytes += event.data.size;
        if (ws.readyState === WebSocket.OPEN) {
          if (ws.bufferedAmount < 8 * 1024 * 1024) ws.send(event.data);
          else pauseTranscription("同步转写传输积压；录音继续，会后可处理完整音频。");
        }
        if (bytes >= 98 * 1024 * 1024 && active.state === "recording") {
          setSession(current => current && { ...current, notice: "录音接近 100 MB，已自动结束并保存。" });
          stop();
        }
      };
      active.onstop = () => {
        stopping.current = true;
        stream.current?.getTracks().forEach(track => track.stop());
        stream.current = null;
        recorder.current = null;
        if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "stop" }));
        else ws.close();
        const file = new File(chunks, "recording.webm", { type: active.mimeType });
        pending.current = { id: created.meeting_id, file };
        downloadUrl.current = URL.createObjectURL(file);
        void save();
      };
      active.onerror = () => {
        setError("录音设备发生错误，正在保存已收到的音频。");
        stop();
      };
      recorder.current = active;
      active.start(1000);
      setSession({ id: created.meeting_id, title, startedAt: Date.now(), phase: "recording", chunks: [], notice: "" });
      onCreated(created.meeting_id);
    } catch (reason) {
      stream.current?.getTracks().forEach(track => track.stop());
      stream.current = null;
      socket.current?.close();
      recorder.current = null;
      setError(reason instanceof DOMException && reason.name === "NotAllowedError"
        ? "麦克风未获授权，请允许此页面使用麦克风后重试。"
        : `无法开始录音：${reason instanceof Error ? reason.message : String(reason)}`);
      if (createdId) onSaved(createdId);
    } finally {
      startGuard.current = false;
      setStarting(false);
    }
  };

  return { session, starting, error, start, stop, retry: save };
}
