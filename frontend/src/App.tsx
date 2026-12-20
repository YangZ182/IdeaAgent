import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { createPortal } from "react-dom";
import { api, jsonRequest } from "./api";
import { InsightCard } from "./components/InsightCard";
import { LiveRecorder } from "./components/LiveRecorder";
import { LiveTranscript } from "./components/LiveTranscript";
import { TranscriptSidebar } from "./components/TranscriptSidebar";
import { usePlaybackCaption } from "./hooks/usePlaybackCaption";
import { useLiveRecording, type RecordingSession } from "./hooks/useLiveRecording";
import { MeetingMemory, PeoplePanel } from "./ManagementPanels";
import type { Meeting, Person, TranscriptChunk } from "./types";

function message(error: unknown) {
  return error instanceof Error ? error.message : "请求失败。";
}

function defaultMeetingTitle(date = new Date()) {
  const part = (value: number) => String(value).padStart(2, "0");
  return `会议 ${date.getFullYear()}-${part(date.getMonth() + 1)}-${part(date.getDate())} ${part(date.getHours())}:${part(date.getMinutes())}:${part(date.getSeconds())}`;
}

function MeetingDuration({ meeting }: { meeting: Meeting }) {
  const [seconds, setSeconds] = useState<number | null>(null);
  if (meeting.status === "recording" || meeting.status === "finalizing") return <>{meeting.status === "recording" ? "录音中" : "保存中"}</>;
  return <>
    {seconds === null ? "时长待获取" : `时长 ${Math.floor(seconds / 60)}分${seconds % 60}秒`}
    <audio hidden preload="metadata" src={`/api/organizer/meetings/${meeting.id}/audio`}
      onLoadedMetadata={event => {
        const duration = event.currentTarget.duration;
        if (Number.isFinite(duration)) setSeconds(Math.floor(duration));
      }} />
  </>;
}

function MeetingActions({ meeting, x, y, onClose, onChanged, onDeleted, activeRecordingId }: {
  meeting: Meeting; x: number; y: number; onClose: () => void;
  onChanged: () => Promise<void>; onDeleted: () => Promise<void>;
  activeRecordingId?: string;
}) {
  const [mode, setMode] = useState<"menu" | "rename" | "delete">("menu");
  const [name, setName] = useState(meeting.title);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const processing = activeRecordingId === meeting.id || ["recording", "finalizing", "processing", "running"].includes(meeting.status);
  useEffect(() => {
    const close = (event: KeyboardEvent) => { if (event.key === "Escape" && !saving) onClose(); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose, saving]);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (mode === "rename" && !name.trim()) return;
    setSaving(true);
    setError("");
    try {
      await api(`/api/organizer/meetings/${meeting.id}`, mode === "delete"
        ? { method: "DELETE" } : jsonRequest("PATCH", { title: name.trim() }));
      if (mode === "delete") await onDeleted();
      else await onChanged();
      onClose();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setSaving(false);
    }
  };
  return createPortal(
    <div className={`meeting-action-backdrop${mode === "menu" ? " is-menu" : ""}`}
      onClick={() => { if (!saving) onClose(); }} onContextMenu={event => { event.preventDefault(); if (!saving) onClose(); }}>
      {mode === "menu" ? <div className="meeting-context-menu" role="menu" aria-label="会议操作"
        style={{ left: Math.max(8, Math.min(x, window.innerWidth - 208)), top: Math.max(8, Math.min(y, window.innerHeight - 106)) }}
        onClick={event => event.stopPropagation()}
        onKeyDown={event => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            const buttons = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
            const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
            buttons[(index + (event.key === "ArrowDown" ? 1 : buttons.length - 1)) % buttons.length]?.focus();
          }
        }}>
        <button role="menuitem" autoFocus onClick={() => setMode("rename")}><span>重命名</span><span aria-hidden="true">↵</span></button>
        <button role="menuitem" className="delete-action" disabled={processing}
          title={processing ? "会议处理完成后可删除" : undefined} onClick={() => setMode("delete")}>删除</button>
      </div> : <form className="meeting-action-dialog" role="dialog" aria-modal="true" aria-labelledby="meeting-action-title"
        onSubmit={submit} onClick={event => event.stopPropagation()}>
        <h2 id="meeting-action-title">{mode === "rename" ? "重命名会议" : "删除会议？"}</h2>
        {mode === "rename" ? <label>会议名称<input autoFocus value={name} disabled={saving} onChange={event => setName(event.target.value)} /></label>
          : <p>将删除「{meeting.title}」的录音、报告和会议记录，此操作无法撤销。</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <div className="meeting-dialog-actions">
          <button type="button" autoFocus={mode === "delete"} disabled={saving} onClick={onClose}>取消</button>
          <button className={mode === "delete" ? "delete-confirm" : "primary"}
            disabled={saving || (mode === "rename" && !name.trim())}>{saving ? "处理中…" : mode === "rename" ? "保存" : "删除会议"}</button>
        </div>
      </form>}
    </div>, document.body,
  );
}

function RecordingWorkspace({ session, onStop, error }: { session: RecordingSession; onStop: () => void; error: string }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    if (session.phase !== "recording") return;
    const update = () => setSeconds(Math.floor((Date.now() - session.startedAt) / 1000));
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, [session.startedAt, session.phase]);
  return <div className="organizer-detail recording-workspace">
    <header className="detail-header"><div><p className="eyebrow">{session.phase === "recording" ? "正在录音" : session.phase === "saving" ? "正在保存录音并收尾转写" : "录音尚未保存"} · {Math.floor(seconds / 60)}分{seconds % 60}秒</p>
      <h1>{session.title}</h1><p>录音期间仅转文字，结束后可手动开启会后处理。</p></div>
      <button type="button" className="danger" disabled={session.phase !== "recording"} onClick={onStop}>结束录音</button></header>
    {session.notice && <p className="banner recording-notice" role="status">{session.notice}</p>}
    {error && <p className="banner error" role="alert">{error}</p>}
    <LiveTranscript chunks={session.chunks} active={session.phase === "recording"} />
  </div>;
}

function OrganizerDetail({ meeting, onChanged }: { meeting: Meeting; onChanged: () => Promise<void> }) {
  const [selectedChunk, setSelectedChunk] = useState<number | null>(null);
  const audio = useRef<HTMLAudioElement>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [captionsEnabled, setCaptionsEnabled] = useState(true);
  const transcript = useMemo(() => (meeting.transcript || []).map(chunk => ({
    ...chunk,
    speaker: meeting.speakers?.find(speaker => speaker.label === chunk.speaker)?.name || chunk.speaker,
  })), [meeting.transcript, meeting.speakers]);
  const caption = usePlaybackCaption(transcript, currentTime, captionsEnabled);

  const seek = (chunk: TranscriptChunk) => {
    setSelectedChunk(chunk.chunk_index);
    if (audio.current) {
      audio.current.currentTime = chunk.start_timestamp;
      void audio.current.play().catch(() => undefined);
    }
  };

  if (!meeting.report && (meeting.source_type === "recording" || meeting.live_transcript?.length)) {
    const recording = meeting.status === "recording" || meeting.status === "finalizing";
    const label = { recording: "正在录音", finalizing: "正在保存录音", recorded: "录音已保存", processing: "正在会后处理", running: "正在会后处理", waiting_user: "等待确认", retryable: "上次处理已中断", error: "处理未完成", draft: "待处理", published: "已保存" }[meeting.status];
    const audioReady = meeting.audio_ready ?? (meeting.status === "recorded" || !!meeting.transcript?.length);
    return <div className="organizer-detail recording-workspace">
      <header className="detail-header"><div><p className="eyebrow">{label}</p><h1>{meeting.title}</h1><p role="status">{meeting.message}</p></div></header>
      {audioReady && <div className="playback-panel"><audio ref={audio} className="audio-player" controls preload="metadata" src={`/api/organizer/meetings/${meeting.id}/audio`} /></div>}
      {!recording && <MeetingMemory meeting={meeting} onChanged={onChanged} onSeek={index => { const chunk = meeting.transcript?.find(item => item.chunk_index === index); if (chunk) seek(chunk); }} />}
      {transcript.length ? <div className="transcript-review"><TranscriptSidebar chunks={transcript} selectedChunkIndex={selectedChunk} onSelect={seek} /></div>
        : <LiveTranscript chunks={meeting.live_transcript || []} active={meeting.status === "recording"} onSeek={audioReady ? seconds => {
        if (audio.current) { audio.current.currentTime = seconds; void audio.current.play().catch(() => undefined); }
      } : undefined} />}
    </div>;
  }
  if (meeting.status === "processing" || meeting.status === "running") {
    return <section className="empty-state"><div className="spinner" /><h2>{meeting.title}</h2><p>{meeting.message}</p></section>;
  }
  if (meeting.status === "error") {
    return <section className="empty-state"><h2>{meeting.title}</h2><p className="error">{meeting.message}</p>
      <MeetingMemory meeting={meeting} onChanged={onChanged} onSeek={() => undefined} /></section>;
  }
  if (!meeting.report || !meeting.transcript) {
    return <section className="empty-state"><h2>{meeting.title}</h2><p>{meeting.message}</p>
      <MeetingMemory meeting={meeting} onChanged={onChanged} onSeek={index => { const c = meeting.transcript?.find(c => c.chunk_index === index); if (c) seek(c); }} /></section>;
  }

  return (
    <div className="organizer-detail">
      <header className="detail-header">
        <div>
          <p className="eyebrow">已保存 · v{meeting.revision}</p>
          <h1>{meeting.title}</h1>
          <p>{meeting.message}</p>
        </div>
      </header>
      <div className="playback-panel">
        <audio ref={audio} className="audio-player" controls preload="metadata"
          src={`/api/organizer/meetings/${meeting.id}/audio`}
          onTimeUpdate={event => setCurrentTime(event.currentTarget.currentTime)} />
        <button type="button" onClick={() => setCaptionsEnabled(value => !value)}>{captionsEnabled ? "关闭字幕" : "开启字幕"}</button>
        {caption && <p className="playback-caption" aria-live="polite">{caption}</p>}
      </div>
      <MeetingMemory meeting={meeting} onChanged={onChanged} onSeek={index => { const c = meeting.transcript?.find(c => c.chunk_index === index); if (c) seek(c); }} />

      <div className="review-layout">
        <div className="review-content">
          {meeting.report.cards.length > 0 && (
            <section>
              <h2>证据卡片</h2>
              <div className="card-grid">
                {meeting.report.cards.map((card) => (
                  <InsightCard
                    key={card.id}
                    card={card}
                    onShowQuote={() => {
                      const chunk = meeting.transcript?.find((item) => item.chunk_index === card.source_chunk_index);
                      if (chunk) seek(chunk);
                    }}
                    onCitation={(url) => window.open(url, "_blank", "noopener,noreferrer")}
                  />
                ))}
              </div>
            </section>
          )}
          {meeting.report.ideas?.length ? (
            <section className="idea-summary">
              <h2>Idea Cards</h2>
              {meeting.report.ideas.map(idea => <article key={idea.idea_id}>
                <h3>{idea.title}</h3>
                <p>{idea.idea || (idea.status === "failed" ? "此 Idea 处理未完成，可重新分析。" : "暂无可提炼的卡片。")}</p>
                {idea.evidence_ids?.map(index => {
                  const chunk = transcript.find(item => item.chunk_index === index);
                  return chunk ? <button key={index} onClick={() => seek(chunk)}>查看依据 {index + 1}</button> : null;
                })}
              </article>)}
            </section>
          ) : meeting.report.idea ? (
            <section className="idea-summary"><h2>短 Idea</h2><p>{meeting.report.idea}</p></section>
          ) : null}
          <section className="markdown-report compact">
            <ReactMarkdown
              components={{ a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a> }}
            >
              {meeting.report.markdown}
            </ReactMarkdown>
          </section>
          <a className="download organizer-download" href={`/api/organizer/meetings/${meeting.id}/report.md`}>下载报告 Markdown</a>
          <a className="download organizer-download" href={`/api/organizer/meetings/${meeting.id}/report.json`}>下载 Idea JSON</a>
        </div>
        <TranscriptSidebar chunks={transcript} selectedChunkIndex={selectedChunk} onSelect={seek} />
      </div>
    </div>
  );
}

function OrganizerApp() {
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<Meeting | null>(null);
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<"meetings" | "people">("meetings");
  const [personId, setPersonId] = useState("");
  const [people, setPeople] = useState<Person[]>([]);
  const [samples, setSamples] = useState<string[]>([]);
  const [selectedSample, setSelectedSample] = useState("");
  const [inputMode, setInputMode] = useState<"recording" | "upload" | "sample">("recording");
  const [contextMenu, setContextMenu] = useState<{ meeting: Meeting; x: number; y: number } | null>(null);

  const live = useLiveRecording(id => {
    setPersonId("");
    setSelectedId(id);
    setDetail(null);
    setView("meetings");
    void api<Meeting[]>("/api/organizer/meetings").then(setMeetings).catch(reason => setError(message(reason)));
  }, id => {
    setTitle("");
    void api<Meeting[]>("/api/organizer/meetings").then(setMeetings).catch(reason => setError(message(reason)));
    void api<Meeting>(`/api/organizer/meetings/${id}`).then(next => setDetail(current => current?.id === id ? next : current)).catch(reason => setError(message(reason)));
  });
  const recording = live.starting || live.session !== null;

  const loadMeetings = useCallback(async () => {
    const rows = await api<Meeting[]>(`/api/organizer/meetings${personId ? `?person_id=${personId}` : ""}`);
    setMeetings(rows);
    setSelectedId((current) => rows.some(row => row.id === current) ? current : rows[0]?.id ?? null);
    setPeople(await api<Person[]>("/api/organizer/people"));
    setSamples(await api<string[]>("/api/organizer/samples"));
    return rows;
  }, [personId]);

  const loadDetail = useCallback(async () => {
    if (!selectedId) return;
    const next = await api<Meeting>(`/api/organizer/meetings/${selectedId}`);
    setDetail(next);
    if (next.status !== "processing" && next.status !== "running") await loadMeetings();
  }, [loadMeetings, selectedId]);

  useEffect(() => {
    void loadMeetings().catch((reason) => setError(message(reason)));
  }, [loadMeetings]);

  useEffect(() => {
    if (!selectedId) return;
    let stopped = false;
    let timer = 0;
    const refresh = async () => {
      try {
        const next = await api<Meeting>(`/api/organizer/meetings/${selectedId}`);
        if (stopped) return;
        setDetail(next);
        if (["recording", "finalizing", "processing", "running", "waiting_user"].includes(next.status)) timer = window.setTimeout(refresh, 2500);
        else await loadMeetings();
      } catch (reason) {
        if (!stopped) setError(message(reason));
      }
    };
    void refresh();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [detail?.status, loadMeetings, selectedId]);

  const saveRecording = async (audio: File, meetingTitle: string, source: "upload" | "recording" = "upload") => {
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.append("file", audio);
      data.append("title", meetingTitle);
      data.append("source_type", source);
      const created = await api<{ meeting_id: string }>("/api/organizer/meetings", { method: "POST", body: data });
      setSelectedId(created.meeting_id);
      setPersonId("");
      setView("meetings");
      setFile(null);
      setTitle("");
      await loadMeetings();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  };

  const upload = async (event: FormEvent) => {
    event.preventDefault();
    if (inputMode === "upload" && file) await saveRecording(file, title.trim() || defaultMeetingTitle());
  };

  const runSample = async () => {
    if (!selectedSample) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`/api/organizer/samples/${encodeURIComponent(selectedSample)}`, { credentials: "same-origin" });
      if (!response.ok) throw new Error("读取会议样本失败。");
      const data = new FormData();
      data.append("file", new File([await response.blob()], selectedSample));
      data.append("title", selectedSample.replace(/\.[^.]+$/, ""));
      data.append("source_type", "sample");
      const created = await api<{ meeting_id: string }>("/api/organizer/meetings", { method: "POST", body: data });
      setSelectedId(created.meeting_id);
      setPersonId("");
      setView("meetings");
      await loadMeetings();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="organizer-shell">
      <aside className="meeting-nav">
        <div className="brand"><span>IA</span><div><strong>IdeaAgent</strong><small>会后简报</small></div></div>
        <div className="view-tabs"><button className={view === "meetings" ? "is-active" : ""} onClick={() => setView("meetings")}>会议</button>
          <button className={view === "people" ? "is-active" : ""} onClick={() => setView("people")}>人物管理</button></div>
        <section className="meeting-entry-card" aria-label="新建会议">
          <header><h2>新建会议</h2><p>选择一种方式开始</p></header>
          <div className="meeting-entry-tabs" aria-label="会议输入方式">
            {([ ["recording", "现场录音"], ["upload", "音频上传"], ["sample", "样本示例"] ] as const).map(([mode, label]) => (
              <button key={mode} type="button" aria-pressed={inputMode === mode} aria-controls={`entry-${mode}`}
                disabled={(recording || busy) && inputMode !== mode} onClick={() => setInputMode(mode)}>{label}</button>
            ))}
          </div>
          <form className="upload-panel" onSubmit={upload}>
            {inputMode !== "sample" && <label>会议标题<input value={title} disabled={recording || busy} onChange={(event) => setTitle(event.target.value)} placeholder="选填，默认使用日期和时间" /></label>}
            <section id="entry-recording" className="entry-panel" hidden={inputMode !== "recording"} aria-label="现场录音">
              <LiveRecorder disabled={busy || live.session?.phase === "saving"} starting={live.starting}
                recording={live.session?.phase === "recording"} pending={live.session !== null}
                message={live.session ? live.session.phase === "recording" ? "正在录音并同步转文字。" : live.session.phase === "saving" ? "正在保存录音并收尾转写…" : "录音尚未保存，请重试或下载。" : "使用本机麦克风录音并同步转文字。"}
                error={live.error} onStart={() => void live.start(title.trim() || defaultMeetingTitle())} onStop={live.stop}
                onRetry={() => void live.retry()} downloadUrl={live.session?.phase === "failed" ? live.session.downloadUrl : undefined}
                onReturn={live.session ? () => { setSelectedId(live.session!.id); setPersonId(""); setView("meetings"); } : undefined} />
            </section>
            <section id="entry-upload" className="entry-panel" hidden={inputMode !== "upload"} aria-label="音频上传">
              <p className="entry-hint">上传已有音频，自动转写并生成报告。</p>
              <label className="file-picker">音频文件<input type="file" disabled={recording || busy} accept=".wav,.mp3,.m4a,.webm,.mp4,.ogg" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
              {file && <p className="pending-audio">待处理：{file.name}</p>}
              <button className="primary" disabled={!file || busy || recording}>{busy ? "保存中…" : "上传并处理"}</button>
            </section>
            <section id="entry-sample" className="entry-panel sample-panel" hidden={inputMode !== "sample"} aria-label="样本示例">
              <p className="entry-hint">选择一个示例，体验会议分析。</p>
              <label>会议样本<select value={selectedSample} disabled={busy || recording} onChange={event => setSelectedSample(event.target.value)}>
                <option value="">选择样本文件</option>{samples.map(sample => <option key={sample} value={sample}>{sample}</option>)}
              </select></label>
              {inputMode === "sample" && selectedSample && <audio controls preload="metadata" src={`/api/organizer/samples/${encodeURIComponent(selectedSample)}`} />}
              <button className="primary" type="button" disabled={!selectedSample || busy || recording} onClick={() => void runSample()}>运行样本</button>
            </section>
          </form>
        </section>
        {error && <p className="error nav-error">{error}</p>}
        <label className="person-filter">按人物筛选<select value={personId} onChange={e => { setPersonId(e.target.value); setView("meetings"); }}>
          <option value="">全部会议</option>{people.map(p => <option key={p.id} value={p.id}>{p.name}{p.is_self ? "（本人）" : ""}</option>)}
        </select></label>
        <nav className="meeting-list" aria-label="会议列表">
          {meetings.map((meeting) => (
            <button className={`meeting-list-item meeting-select${meeting.id === selectedId ? " is-active" : ""}`}
              key={meeting.id} aria-pressed={meeting.id === selectedId}
              onClick={() => { setSelectedId(meeting.id); setView("meetings"); }}
              onContextMenu={event => { event.preventDefault(); setContextMenu({ meeting, x: event.clientX, y: event.clientY }); }}
              onKeyDown={event => {
                if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
                  event.preventDefault();
                  const rect = event.currentTarget.getBoundingClientRect();
                  setContextMenu({ meeting, x: rect.left + 12, y: rect.top + 12 });
                }
              }}>
              <strong>{meeting.title}</strong>
              <span>{{ sample: "示例样本", recording: "现场录制", upload: "导入录音", "": "来源未标记" }[meeting.source_type]} · <MeetingDuration key={`${meeting.id}-${meeting.status}`} meeting={meeting} /></span>
              <span>{meeting.status === "published" || meeting.status === "draft" ? "已保存" : meeting.message}</span>
            </button>
          ))}
        </nav>
        <div className="nav-footer">会议与人物记忆自动保存在本机</div>
      </aside>
      {contextMenu && <MeetingActions key={contextMenu.meeting.id} {...contextMenu} activeRecordingId={live.session?.id} onClose={() => setContextMenu(null)}
        onChanged={async () => { await loadMeetings(); await loadDetail(); }}
        onDeleted={async () => {
          const rows = await loadMeetings();
          if (!rows.some(row => row.id === selectedId)) setDetail(null);
          else await loadDetail();
        }} />}
      <section className="workspace">
        {view === "people" ? <PeoplePanel onChanged={loadDetail} onFilter={id => { setPersonId(id); setView("meetings"); }} /> :
          live.session && selectedId === live.session.id ? <RecordingWorkspace session={live.session} onStop={live.stop} error={live.error} /> :
          detail ? <OrganizerDetail
            key={`${detail.id}-${detail.revision}-${(detail.history || []).map(item => `${item.source_id}:${item.source_version}:${item.selected}`).join("|")}`}
            meeting={detail}
            onChanged={loadDetail}
          /> : <div className="empty-state"><h2>录制或导入一段会议录音</h2><p>录音和处理结果会按会议保存在本机。</p></div>}
      </section>
    </div>
  );
}

export default function App() {
  return <OrganizerApp />;
}
