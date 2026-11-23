import { useEffect, useState } from "react";
import { api, jsonRequest } from "../api";
import type { Meeting, Person } from "../types";

const errorText = (error: unknown) => error instanceof Error ? error.message : "请求失败。";

export function PeoplePanel({ onFilter, onChanged }: {
  onFilter: (id: string) => void; onChanged: () => Promise<void>;
}) {
  const [people, setPeople] = useState<Person[]>([]);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [preview, setPreview] = useState<{ people: number; meetings: number; pending: string[]; warnings: { id: string; message: string }[] } | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { void api<Person[]>("/api/organizer/people").then(setPeople).catch(e => setError(errorText(e))); }, []);
  const run = async (task: () => Promise<unknown>) => {
    setBusy(true); setError("");
    try { await task(); setPeople(await api<Person[]>("/api/organizer/people")); await onChanged(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  };
  return <section className="memory-panel people-panel">
    <p className="eyebrow">本地人物库</p><h1>人物与会议历史</h1>
    <p>声纹自动关联会议。识别不确定时保留未知人物，命名和纠正可在事后完成。</p>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="people-grid">{people.map(person => <PersonCard key={person.id} person={person} people={people}
      busy={busy} run={run} onFilter={onFilter} />)}</div>
    {!people.length && <p>上传录音后，有效的新声纹会创建未命名人物；也可以导入父项目资料。</p>}
    <details className="import-panel"><summary>导入父项目旧资料</summary>
      <p>导入联系人、声纹和会议到当前管理页。原始资料保留，重复导入会跳过已导入会议。</p>
      <button disabled={busy} onClick={() => void run(async () => setPreview(await api("/api/organizer/import/preview")))}>预览可导入资料</button>
      {preview && <><p>{preview.people} 位联系人，{preview.meetings} 场会议，{preview.pending.length} 场尚未导入。</p>
        {preview.warnings.map(w => <p key={w.id}>{w.id.slice(0, 8)}：{w.message}</p>)}
        <button disabled={busy} onClick={() => void run(async () => {
          const output = await api<{ imported: string[]; failures: { id: string; message: string }[] }>("/api/organizer/import", { method: "POST" });
          setResult(`本次导入 ${output.imported.length} 场会议。${output.failures.map(f => `${f.id}: ${f.message}`).join("；")}`);
          setPreview(await api("/api/organizer/import/preview"));
        })}>开始导入</button></>}
      {result && <p role="status">{result}</p>}
    </details>
  </section>;
}

function PersonCard({ person, people, busy, run, onFilter }: {
  person: Person; people: Person[]; busy: boolean; run: (task: () => Promise<unknown>) => Promise<void>;
  onFilter: (id: string) => void;
}) {
  const [name, setName] = useState(person.name);
  const [target, setTarget] = useState("");
  return <article className="person-card">
    <h2>{person.name}{person.is_self ? " · 本人" : ""}</h2><p>{person.meeting_count} 场相关会议</p>
    <label>人物名称<input value={name} maxLength={100} onChange={e => setName(e.target.value)} /></label>
    <div className="action-row">
      <button disabled={busy || !name.trim() || name === person.name} onClick={() => void run(() => api(`/api/organizer/people/${person.id}`, jsonRequest("PATCH", { name })))}>保存名称</button>
      <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/people/${person.id}`, jsonRequest("PATCH", { is_self: !person.is_self })))}>{person.is_self ? "取消本人标记" : "标记为本人"}</button>
      <button onClick={() => onFilter(person.id)}>查看相关会议</button>
    </div>
    <details><summary>合并重复人物</summary><p>将此人物的会议和参考声纹关联到目标人物，并标记受影响报告待重新分析。</p>
      <select aria-label={`将${person.name}合并到`} value={target} onChange={e => setTarget(e.target.value)}>
        <option value="">选择目标人物</option>{people.filter(p => p.id !== person.id).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select><button disabled={busy || !target} onClick={() => void run(() => api(`/api/organizer/people/${person.id}/merge`, jsonRequest("POST", { target_id: target })))}>合并到所选人物</button>
    </details>
  </article>;
}

export function MeetingMemory({ meeting, onChanged, onSeek }: {
  meeting: Meeting; onChanged: () => Promise<void>; onSeek: (index: number) => void;
}) {
  const [people, setPeople] = useState<Person[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [opened, setOpened] = useState(false);
  useEffect(() => { void api<Person[]>("/api/organizer/people").then(setPeople).catch(e => setError(errorText(e))); }, [meeting.id]);
  const run = async (task: () => Promise<unknown>) => {
    setError(""); setBusy(true);
    try { await task(); await onChanged(); } catch (e) { setError(errorText(e)); } finally { setBusy(false); }
  };
  const clarify = async (action: string) => {
    await api(`/api/organizer/meetings/${meeting.id}/clarifications`, jsonRequest("POST", {
      action, answers: action === "submit" ? Object.entries(answers).filter(([, answer]) => answer.trim()).map(([id, answer]) => ({ id: Number(id), answer })) : [],
    }));
    setOpened(action === "open"); setAnswers({});
  };
  return <section className="memory-panel meeting-memory">
    {error && <p className="error" role="alert">{error}</p>}
    {meeting.stale ? <p className="stale-banner">人物或历史上下文已变化。请重新分析后发布；已有发布版保持原样。</p> : null}
    <div className="action-row"><button disabled={busy || meeting.status === "processing"} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/reanalyze`, { method: "POST" }))}>重新分析（复用转写）</button>
      {meeting.published_at && <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/unpublish`, { method: "POST" }))}>撤回发布</button>}</div>
    <details open={meeting.status === "waiting_user"}><summary>本场人物与历史上下文</summary>
      <h3>本场人物</h3>
      {(meeting.speakers || []).map(speaker => <div className="speaker-row" key={speaker.label}>
        <span>{speaker.label} · {speaker.name || "未关联"} · {{ automatic: "自动匹配", new: "新人物", manual: "人工指定", conflict: "匹配冲突", unknown: "未知" }[speaker.method] || speaker.method}</span>
        <button onClick={() => { const c = meeting.transcript?.find(c => c.speaker === speaker.label); if (c) onSeek(c.chunk_index); }}>回听</button>
        <select aria-label={`${speaker.label}关联人物`} value={speaker.person_id || ""} disabled={busy} onChange={e => void run(() => api(`/api/organizer/meetings/${meeting.id}/speakers/${speaker.label}`, jsonRequest("PATCH", { person_id: e.target.value || null })))}>
          <option value="">不关联人物</option>{people.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        {speaker.person_id && <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/speakers/${speaker.label}`, jsonRequest("PATCH", { person_id: speaker.person_id, add_sample: true })))}>登记为参考声纹</button>}
      </div>)}
      <h3>历史使用记录</h3><p>最多提供20场候选，采用最多5场。历史入口仅向组织者开放。</p>
      {(meeting.history || []).map(item => <div className="history-row" key={item.source_id}>
        <span>{item.created_at.slice(0, 10)} · {item.title} · {item.selected ? "综合采用" : "规划候选"} · v{item.source_version}</span>
        <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/history`, jsonRequest("PUT", {
          excluded_ids: [...new Set([...(meeting.excluded_history || []), item.source_id])],
        })))}>排除此历史</button>
      </div>)}
      {!meeting.history?.length && <p>本场没有提供相关历史。</p>}
      {!!meeting.excluded_history?.length && <button disabled={busy} onClick={() => void run(() => api(`/api/organizer/meetings/${meeting.id}/history`, jsonRequest("PUT", { excluded_ids: [] })))}>恢复已排除历史</button>}
    </details>
    {meeting.status === "waiting_user" && <div className="clarification-panel"><h2>调研前需要明确的问题</h2>
      <p>只询问影响想法取舍和检索方向的问题。达到现有询问上限后会采用明确标注的保守假设。</p>
      {!opened ? <button disabled={busy} onClick={() => void run(() => clarify("open"))}>查看并回答问题</button> : <>
        {(meeting.questions || []).map(q => <label key={q.id}>{q.question}<small>{q.reason}</small>
          <textarea maxLength={2000} value={answers[q.id] || ""} onChange={e => setAnswers({ ...answers, [q.id]: e.target.value })} />
        </label>)}
        <div className="action-row"><button disabled={busy || !Object.values(answers).some(a => a.trim())} onClick={() => void run(() => clarify("submit"))}>提交答复</button>
          <button disabled={busy} onClick={() => void run(() => clarify("later"))}>稍后回答</button></div>
      </>}
    </div>}
  </section>;
}
