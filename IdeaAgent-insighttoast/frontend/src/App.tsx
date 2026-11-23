import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { ApiError, api, jsonRequest } from "./api";
import { InsightCard } from "./components/InsightCard";
import { ReportView } from "./components/ReportView";
import { TranscriptSidebar } from "./components/TranscriptSidebar";
import { MeetingMemory, PeoplePanel } from "./ManagementPanels";
import type { Grant, Meeting, Person, ReportPayload, TranscriptChunk } from "./types";

function message(error: unknown) {
  return error instanceof Error ? error.message : "请求失败。";
}

function LoginCard({ onLogin }: { onLogin: (password: string) => Promise<void> }) {
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onLogin(password);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <form className="auth-card" onSubmit={submit}>
        <p className="eyebrow">组织者入口</p>
        <h1>审核并发布会后简报</h1>
        <label>
          组织者密码
          <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoFocus />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy || !password}>{busy ? "登录中…" : "登录"}</button>
        <a href="/participant">我是参会者</a>
      </form>
    </div>
  );
}

function OrganizerDetail({ meeting, onChanged }: { meeting: Meeting; onChanged: () => Promise<void> }) {
  const [selectedChunk, setSelectedChunk] = useState<number | null>(null);
  const [grants, setGrants] = useState<Grant[]>([]);
  const [participantName, setParticipantName] = useState("");
  const [newCode, setNewCode] = useState("");
  const [error, setError] = useState("");
  const audio = useRef<HTMLAudioElement>(null);
  const [historyReviewed, setHistoryReviewed] = useState(false);

  const loadGrants = useCallback(async () => {
    if (meeting.status !== "published") return;
    setGrants(await api<Grant[]>(`/api/organizer/meetings/${meeting.id}/grants`));
  }, [meeting.id, meeting.status]);

  useEffect(() => {
    if (meeting.status !== "published") return;
    let active = true;
    const refresh = async () => {
      try {
        const rows = await api<Grant[]>(`/api/organizer/meetings/${meeting.id}/grants`);
        if (active) setGrants(rows);
      } catch (reason) {
        if (active) setError(message(reason));
      }
    };
    void refresh();
    return () => { active = false; };
  }, [meeting.id, meeting.status]);

  const seek = (chunk: TranscriptChunk) => {
    setSelectedChunk(chunk.chunk_index);
    if (audio.current) {
      audio.current.currentTime = chunk.start_timestamp;
      void audio.current.play().catch(() => undefined);
    }
  };

  const publish = async () => {
    setError("");
    try {
      await api(`/api/organizer/meetings/${meeting.id}/publish`, jsonRequest("POST", { acknowledge_history: historyReviewed }));
      await onChanged();
    } catch (reason) {
      setError(message(reason));
    }
  };

  const createGrant = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      const created = await api<{ access_code: string }>(
        `/api/organizer/meetings/${meeting.id}/grants`,
        jsonRequest("POST", { participant_name: participantName }),
      );
      setParticipantName("");
      setNewCode(created.access_code);
      await loadGrants();
    } catch (reason) {
      setError(message(reason));
    }
  };

  const revoke = async (grantId: string) => {
    setError("");
    try {
      await api(`/api/organizer/grants/${grantId}/revoke`, { method: "POST" });
      await loadGrants();
    } catch (reason) {
      setError(message(reason));
    }
  };

  if (meeting.status === "processing") {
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
          <p className="eyebrow">{meeting.status === "published" ? "已发布" : "待审核草稿"} · v{meeting.revision}</p>
          <h1>{meeting.title}</h1>
          <p>{meeting.message}</p>
        </div>
        {(meeting.status === "draft" || meeting.status === "published") && <div>
          {!!meeting.history?.length && <label className="history-ack"><input type="checkbox" checked={historyReviewed} onChange={e => setHistoryReviewed(e.target.checked)} />已审核报告及历史内容，同意发布</label>}
          <button className="primary" disabled={!!meeting.stale || (!!meeting.history?.length && !historyReviewed)} onClick={() => void publish()}>{meeting.published_at ? "更新发布版" : "发布简报"}</button>
        </div>}
      </header>
      {error && <p className="error banner" role="alert">{error}</p>}
      <audio ref={audio} className="audio-player" controls preload="metadata" src={`/api/organizer/meetings/${meeting.id}/audio`} />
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
          <section className="markdown-report compact">
            <ReactMarkdown
              components={{ a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a> }}
            >
              {meeting.report.markdown}
            </ReactMarkdown>
          </section>
          {meeting.status === "published" && (
            <section className="grants-panel">
              <div>
                <p className="eyebrow">逐场授权</p>
                <h2>参会者访问</h2>
                <p>访问码只在创建后显示一次。撤权会立即拦截页面和下载接口。</p>
              </div>
              <form className="inline-form" onSubmit={createGrant}>
                <select aria-label="选择本场参会人" value="" onChange={e => setParticipantName(e.target.value)}><option value="">选择人物或填写姓名</option>
                  {(meeting.speakers || []).filter(s => s.name).map(s => <option key={s.label} value={s.name!}>{s.name}</option>)}
                </select>
                <input
                  placeholder="参会者姓名"
                  value={participantName}
                  onChange={(event) => setParticipantName(event.target.value)}
                  maxLength={100}
                />
                <button className="primary" disabled={!participantName.trim()}>生成访问码</button>
              </form>
              {newCode && (
                <div className="access-code" role="status">
                  <code>{newCode}</code>
                  <button type="button" onClick={() => void navigator.clipboard.writeText(newCode)}>复制</button>
                </div>
              )}
              <div className="grant-list">
                {grants.map((grant) => (
                  <div key={grant.id}>
                    <span><strong>{grant.participant_name}</strong>{grant.revoked_at ? " · 已撤权" : " · 可访问"}</span>
                    {!grant.revoked_at && <button className="danger" type="button" onClick={() => void revoke(grant.id)}>撤权</button>}
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
        <TranscriptSidebar chunks={meeting.transcript} selectedChunkIndex={selectedChunk} onSelect={seek} />
      </div>
    </div>
  );
}

function OrganizerApp() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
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

  const loadMeetings = useCallback(async () => {
    const rows = await api<Meeting[]>(`/api/organizer/meetings${personId ? `?person_id=${personId}` : ""}`);
    setMeetings(rows);
    setSelectedId((current) => rows.some(row => row.id === current) ? current : rows[0]?.id ?? null);
    setPeople(await api<Person[]>("/api/organizer/people"));
    return rows;
  }, [personId]);

  const loadDetail = useCallback(async () => {
    if (!selectedId) return;
    const next = await api<Meeting>(`/api/organizer/meetings/${selectedId}`);
    setDetail(next);
    if (next.status !== "processing") await loadMeetings();
  }, [loadMeetings, selectedId]);

  useEffect(() => {
    void loadMeetings()
      .then(() => setAuthenticated(true))
      .catch((reason) => {
        if (reason instanceof ApiError && reason.status === 401) setAuthenticated(false);
        else setError(message(reason));
      });
  }, [loadMeetings]);

  useEffect(() => {
    if (!authenticated || !selectedId) return;
    let stopped = false;
    let timer = 0;
    const refresh = async () => {
      try {
        const next = await api<Meeting>(`/api/organizer/meetings/${selectedId}`);
        if (stopped) return;
        setDetail(next);
        if (next.status === "processing") timer = window.setTimeout(refresh, 2500);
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
  }, [authenticated, loadMeetings, selectedId]);

  const login = async (password: string) => {
    await api("/api/organizer/login", jsonRequest("POST", { password }));
    setAuthenticated(true);
    await loadMeetings();
  };

  const upload = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const data = new FormData();
      data.append("file", file);
      data.append("title", title);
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

  if (authenticated === null) return <div className="auth-shell"><div className="spinner" /></div>;
  if (!authenticated) return <LoginCard onLogin={login} />;

  return (
    <div className="organizer-shell">
      <aside className="meeting-nav">
        <div className="brand"><span>IA</span><div><strong>IdeaAgent</strong><small>会后简报</small></div></div>
        <div className="view-tabs"><button className={view === "meetings" ? "is-active" : ""} onClick={() => setView("meetings")}>会议</button>
          <button className={view === "people" ? "is-active" : ""} onClick={() => setView("people")}>人物管理</button></div>
        <form className="upload-panel" onSubmit={upload}>
          <label>会议标题<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="可留空" /></label>
          <label className="file-picker">选择录音<input type="file" accept=".wav,.mp3,.m4a" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /></label>
          <button className="primary" disabled={!file || busy}>{busy ? "提交中…" : "上传并处理"}</button>
        </form>
        {error && <p className="error nav-error">{error}</p>}
        <label className="person-filter">按人物筛选<select value={personId} onChange={e => { setPersonId(e.target.value); setView("meetings"); }}>
          <option value="">全部会议</option>{people.map(p => <option key={p.id} value={p.id}>{p.name}{p.is_self ? "（本人）" : ""}</option>)}
        </select></label>
        <nav className="meeting-list" aria-label="会议列表">
          {meetings.map((meeting) => (
            <button
              key={meeting.id}
              className={meeting.id === selectedId ? "is-active" : ""}
              onClick={() => setSelectedId(meeting.id)}
            >
              <strong>{meeting.title}</strong>
              <span>{meeting.status === "published" ? "已发布" : meeting.status === "draft" ? "待审核" : meeting.message}</span>
            </button>
          ))}
        </nav>
        <div className="nav-footer"><a href="/participant">参会者入口</a></div>
      </aside>
      <section className="workspace">
        {view === "people" ? <PeoplePanel onChanged={loadDetail} onFilter={id => { setPersonId(id); setView("meetings"); }} /> :
          detail ? <OrganizerDetail key={`${detail.id}-${detail.revision}`} meeting={detail} onChanged={loadDetail} /> : <div className="empty-state"><h2>上传一段会议录音</h2><p>处理结果会保存在快速版的独立私有目录。</p></div>}
      </section>
    </div>
  );
}

function ParticipantApp() {
  const [accessCode, setAccessCode] = useState("");
  const [meetingId, setMeetingId] = useState<string | null>(null);
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadReport = useCallback(async (id: string) => {
    const payload = await api<ReportPayload>(`/api/participant/meetings/${id}/report`);
    setMeetingId(id);
    setReport(payload);
  }, []);

  useEffect(() => {
    void api<{ meeting_id: string }>("/api/participant/session")
      .then((session) => loadReport(session.meeting_id))
      .catch((reason) => {
        if (!(reason instanceof ApiError && reason.status === 401)) setError(message(reason));
      });
  }, [loadReport]);

  const login = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const session = await api<{ meeting_id: string }>(
        "/api/participant/login",
        jsonRequest("POST", { access_code: accessCode.trim() }),
      );
      setAccessCode("");
      await loadReport(session.meeting_id);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  };

  const logout = async () => {
    await api("/api/participant/logout", { method: "POST" });
    setMeetingId(null);
    setReport(null);
    setError("");
  };

  if (!report || !meetingId) {
    return (
      <div className="auth-shell participant-auth">
        <form className="auth-card" onSubmit={login}>
          <p className="eyebrow">参会者入口</p>
          <h1>查看本场已发布报告</h1>
          <p>访问码由组织者逐人发放。录音和完整逐字稿不会在此页面提供。</p>
          <label>本场访问码<input value={accessCode} onChange={(event) => setAccessCode(event.target.value)} autoFocus /></label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" disabled={busy || !accessCode.trim()}>{busy ? "验证中…" : "打开报告"}</button>
          <a href="/">返回组织者入口</a>
        </form>
      </div>
    );
  }

  return (
    <div className="participant-shell">
      <header className="participant-toolbar">
        <a className="brand compact-brand" href="/participant"><span>IA</span><strong>IdeaAgent 简报</strong></a>
        <div>
          <a className="download" href={`/api/participant/meetings/${meetingId}/report.md`}>下载 Markdown</a>
          <button className="text-button" onClick={() => void logout()}>退出</button>
        </div>
      </header>
      <ReportView report={report} />
    </div>
  );
}

export default function App() {
  return window.location.pathname.startsWith("/participant") ? <ParticipantApp /> : <OrganizerApp />;
}
