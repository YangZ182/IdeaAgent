import { useEffect, useState } from "react";
import { api, jsonRequest } from "./api";
import type { Meeting, Person } from "./types";

type Run = (task: () => Promise<unknown>) => Promise<void>;

export function PeoplePanel({ onChanged, onFilter }: {
  onChanged: () => Promise<unknown>; onFilter: (id: string) => void;
}) {
  const [people, setPeople] = useState<Person[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<{ people: number; meetings: number; pending: string[]; warnings: { id: string; message: string }[] } | null>(null);
  const [result, setResult] = useState("");
  const [newName, setNewName] = useState("");
  useEffect(() => { let active = true; void api<Person[]>("/api/organizer/people").then(p => { if (active) setPeople(p); }).catch(e => { if (active) setError(String(e)); }); return () => { active = false; }; }, []);
  const run: Run = async task => {
    setError(""); setBusy(true);
    try { await task(); setPeople(await api("/api/organizer/people")); await onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  return <section className="people-panel"><p className="eyebrow">统一人物档案</p><h1>人物与会议历史</h1>
    <p>每场会议保留一份记录。人物关联用于归档和检索相关历史。</p>
    {error && <p className="error" role="alert">{error}</p>}
    <form className="inline-form" onSubmit={event => { event.preventDefault(); void run(async () => {
      await api("/api/organizer/people", jsonRequest("POST", { name: newName.trim() }));
      setNewName("");
    }); }}>
      <input value={newName} maxLength={100} onChange={event => setNewName(event.target.value)} placeholder="新人物姓名" />
      <button className="primary" disabled={busy || !newName.trim()}>新建人物</button>
    </form>
    <div className="people-grid">{people.map(p => <PersonCard key={`${p.id}-${p.name}-${p.is_self}`} person={p} people={people} busy={busy} run={run} onFilter={onFilter} />)}</div>
    {!people.length && <p>上传录音后，有效的新声纹会建立未命名人物。也可以导入已有资料。</p>}
    <details className="memory-panel"><summary>导入父项目旧资料</summary><p>复制联系人、声纹和旧会议，原资料保留；重复导入会跳过已有会议。</p>
      <button disabled={busy} onClick={() => void run(async () => setPreview(await api("/api/organizer/import/preview")))}>预览可导入资料</button>
      {preview && <><p>{preview.people} 位联系人，{preview.meetings} 场会议，{preview.pending.length} 场尚未导入。</p>
        {preview.warnings.map(w => <p key={w.id}>{w.id.slice(0, 8)}：{w.message}</p>)}
        <button disabled={busy} onClick={() => void run(async () => {
          const output = await api<{ imported: string[]; failures: { id: string; message: string }[] }>("/api/organizer/import", { method: "POST" });
          setResult(`导入 ${output.imported.length} 场。${output.failures.map(f => `${f.id}: ${f.message}`).join("；")}`);
          setPreview(await api("/api/organizer/import/preview"));
        })}>开始导入</button></>}{result && <p role="status">{result}</p>}
    </details>
  </section>;
}

function PersonCard({ person, people, busy, run, onFilter }: {
  person: Person; people: Person[]; busy: boolean; run: Run; onFilter: (id: string) => void;
}) {
  const [name, setName] = useState(person.name);
  const [target, setTarget] = useState("");
  return <article className="person-card"><h2>{person.name}{person.is_self ? " · 本人" : ""}</h2><p>{person.meeting_count} 场相关会议</p>
    <label>人物名称<input value={name} maxLength={100} onChange={e => setName(e.target.value)} /></label>
    <div className="action-row"><button disabled={busy || !name.trim() || name === person.name} onClick={() => void run(() => api(`/api/organizer/people/${person.id}`, jsonRequest("PATCH", { name })))}>保存名称</button>
      <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/people/${person.id}`, jsonRequest("PATCH", { is_self: !person.is_self })))}>{person.is_self ? "取消本人标记" : "标记为本人"}</button>
      <button onClick={() => onFilter(person.id)}>查看相关会议</button></div>
    <details><summary>合并重复人物</summary><p>关联到目标人物，并标记受影响报告待重新分析。</p>
      <select aria-label={`将${person.name}合并到`} value={target} onChange={e => setTarget(e.target.value)}><option value="">选择目标人物</option>
        {people.filter(p => p.id !== person.id).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
      <button disabled={busy || !target} onClick={() => void run(() => api(`/api/organizer/people/${person.id}/merge`, jsonRequest("POST", { target_id: target })))}>合并到所选人物</button>
    </details></article>;
}

export function MeetingMemory({ meeting, onChanged, onSeek }: {
  meeting: Meeting; onChanged: () => Promise<void>; onSeek: (index: number) => void;
}) {
  const [people, setPeople] = useState<Person[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [opened, setOpened] = useState(false);
  useEffect(() => {
    setOpened(false);
    setAnswers({});
  }, [meeting.id, meeting.clarification_batch_id]);
  useEffect(() => { let active = true; void api<Person[]>("/api/organizer/people").then(p => { if (active) setPeople(p); }).catch(e => { if (active) setError(String(e)); }); return () => { active = false; }; }, [meeting.id]);
  const run: Run = async task => {
    setError(""); setBusy(true); try { await task(); await onChanged(); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  };
  const clarify = async (action: string) => {
    await api(`/api/organizer/meetings/${meeting.id}/clarifications`, jsonRequest("POST", {
      action,
      clarification_batch_id: meeting.clarification_batch_id,
      answers: action === "submit" ? Object.entries(answers).filter(([, answer]) => answer.trim()).map(([id, answer]) => ({ id: Number(id), answer })) : [],
    })); setOpened(action === "open"); setAnswers({});
  };
  const methods: Record<string, string> = { automatic: "自动匹配", new: "新人物", manual: "人工指定", conflict: "匹配冲突", unknown: "未知" };
  const processing = ["recording", "finalizing", "processing", "running"].includes(meeting.status);
  const firstProcessing = meeting.source_type === "recording" && !meeting.transcript?.length && !meeting.report;
  return <section className="memory-panel meeting-memory">
    {error && <p className="error" role="alert">{error}</p>}
    {meeting.stale ? <p className="stale-banner">人物或历史已变化。请重新分析以更新报告。</p> : null}
    <div className="action-row"><button className={firstProcessing ? "primary" : undefined} disabled={busy || processing} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/reanalyze`, { method: "POST" }))}>{firstProcessing ? "开始会后处理" : "重新分析（复用转写）"}</button>
      {!!meeting.speakers?.length && <button disabled={busy || processing} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/speakers/refresh`, { method: "POST" }))}>重新比对说话人</button>}
    </div>
    {firstProcessing && <p className="postprocessing-hint">手动开启后，将区分人物、校正转写，并进行澄清与调研。</p>}
    {!firstProcessing && <details open={meeting.status === "waiting_user" || undefined}><summary>本场人物与历史上下文</summary><h3>本场人物</h3>
      {(meeting.speakers || []).map(s => <div className="speaker-row" key={s.label}><span>{s.label} · {s.name || "未关联"} · {methods[s.method] || s.method}</span>
        <button onClick={() => { const c = meeting.transcript?.find(c => c.speaker === s.label); if (c) onSeek(c.chunk_index); }}>回听</button>
        <select aria-label={`${s.label}关联人物`} value={s.person_id || ""} disabled={busy} onChange={e => void run(() => api(`/api/organizer/meetings/${meeting.id}/speakers/${s.label}`, jsonRequest("PATCH", { person_id: e.target.value || null })))}>
          <option value="">不关联人物</option>{people.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        {s.person_id && <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/speakers/${s.label}`, jsonRequest("PATCH", { person_id: s.person_id, add_sample: true })))}>登记为参考声纹</button>}
      </div>)}
      <h3>历史使用记录</h3><p>最多20场候选，综合采用最多5场。</p>
      {(meeting.history || []).map(h => <div className="history-row" key={h.source_id}><span>{h.created_at.slice(0, 10)} · {h.title} · {h.selected ? "综合采用" : "规划候选"} · v{h.source_version}<br />{h.summary}</span>
        <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/history`, jsonRequest("PUT", { excluded_ids: [...new Set([...(meeting.excluded_history || []), h.source_id])] })))}>排除此历史</button></div>)}
      {!meeting.history?.length && <p>本场没有提供相关历史。</p>}
      {!!meeting.excluded_history?.length && <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/history`, jsonRequest("PUT", { excluded_ids: [] })))}>恢复已排除历史</button>}
    </details>}
    {meeting.status === "waiting_user" && <div className="clarification-panel"><h2>调研前需要明确的问题</h2><p>达到现有询问上限后，会采用明确标注的保守假设。</p>
      {!opened ? <button disabled={busy} onClick={() => void run(() => clarify("open"))}>查看并回答问题</button> : <>
        {(meeting.questions || []).map(q => <label key={q.id}>{q.idea_titles?.length ? <strong>{q.idea_titles.join(" / ")}</strong> : null}{q.question}<small>{q.reason}</small><textarea maxLength={2000} value={answers[q.id] || ""} onChange={e => setAnswers({ ...answers, [q.id]: e.target.value })} /></label>)}
        <div className="action-row"><button disabled={busy || !Object.values(answers).some(a => a.trim())} onClick={() => void run(() => clarify("submit"))}>提交答复</button>
          <button disabled={busy} onClick={() => void run(() => clarify("later"))}>稍后回答</button></div></>}
    </div>}
  </section>;
}
