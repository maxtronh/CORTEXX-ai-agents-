import { useCallback, useEffect, useState } from "react";
import { FileCode2, FilePlus2, FolderOpen, Play, RefreshCw, Save, TerminalSquare, Upload } from "lucide-react";

type Project = { id: string; name: string; status: string };
type Artifact = {
  id: string; project_id: string; filename: string; media_type: string;
  size_bytes: number; sha256: string; created_at: string;
};
type Job = {
  id: string; project_id: string; owner_id: string; job_type: string; status: string;
  payload: Record<string, unknown>; result: Record<string, unknown> | null;
  error_code: string | null; error_message: string | null; attempt_count: number;
  max_attempts: number; progress: number; created_at: string; updated_at: string;
  started_at: string | null; completed_at: string | null; cancel_requested_at: string | null;
  next_attempt_at: string | null;
};
type Notice = { kind: "error" | "success" | "info"; text: string };
type Extraction = { artifact_id: string; filename: string; format: string; text: string; truncated: boolean };

const apiBase = (import.meta.env.VITE_CONTROL_API_URL ?? "http://localhost:3000").replace(/\/$/, "");
const editableExtensions = new Set([".txt", ".md", ".sql", ".json", ".csv"]);

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Authorization", "Bearer " + token);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(apiBase + path, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const raw = await response.text();
  let data: unknown = null;
  if (raw) { try { data = JSON.parse(raw); } catch { data = { detail: raw }; } }
  if (!response.ok) {
    const body = data as { detail?: string; message?: string };
    throw new Error(body?.detail ?? body?.message ?? "Request failed (" + response.status + ")");
  }
  return data as T;
}

function extensionOf(name: string) {
  const index = name.lastIndexOf(".");
  return index < 0 ? "" : name.slice(index).toLowerCase();
}

export function IDEWorkspace({
  token, project, onNotice, onJobCreated,
}: {
  token: string;
  project: Project | null;
  onNotice: (notice: Notice | null) => void;
  onJobCreated: (job: Job) => void;
}) {
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filename, setFilename] = useState("analysis.json");
  const [editorText, setEditorText] = useState('[\n  { "region": "West", "revenue": 120 },\n  { "region": "East", "revenue": 95 }\n]');
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [consoleJob, setConsoleJob] = useState<Job | null>(null);
  const [consoleLines, setConsoleLines] = useState<string[]>(["TIMELORE execution console ready.", "This console reports durable agent-job output; it does not expose a host shell."]);

  const loadArtifacts = useCallback(async () => {
    if (!project) { setArtifacts([]); return; }
    setLoading(true);
    try {
      const data = await request<Artifact[]>("/api/artifacts?project_id=" + encodeURIComponent(project.id) + "&limit=100", token);
      setArtifacts(data);
    } catch (error) {
      onNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not load project files." });
    } finally { setLoading(false); }
  }, [token, project, onNotice]);

  useEffect(() => { void loadArtifacts(); }, [loadArtifacts]);

  useEffect(() => {
    if (!consoleJob || !["queued", "running", "retrying"].includes(consoleJob.status)) return;
    let active = true;
    const timer = window.setInterval(async () => {
      try {
        const updated = await request<Job>("/api/jobs/" + encodeURIComponent(consoleJob.id), token);
        if (!active) return;
        setConsoleJob(updated);
        if (["completed", "failed", "cancelled"].includes(updated.status)) {
          setConsoleLines(current => [...current, "Job " + updated.status + ": " + updated.id]);
          if (updated.result) setConsoleLines(current => [...current, JSON.stringify(updated.result, null, 2)]);
          if (updated.error_message) setConsoleLines(current => [...current, updated.error_code + ": " + updated.error_message]);
        }
      } catch (error) {
        if (active) setConsoleLines(current => [...current, "Status refresh failed: " + (error instanceof Error ? error.message : "unknown error")]);
      }
    }, 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [consoleJob?.id, consoleJob?.status, token]);

  async function openArtifact(item: Artifact) {
    setBusy(true);
    onNotice(null);
    try {
      const extracted = await request<Extraction>("/api/artifacts/" + encodeURIComponent(item.id) + "/extract", token);
      setSelectedId(item.id);
      setFilename(item.filename);
      setEditorText(extracted.text);
      setDirty(false);
      if (extracted.truncated) onNotice({ kind: "info", text: "Preview was truncated by the extraction service. Original file remains unchanged." });
    } catch (error) {
      onNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not open file." });
    } finally { setBusy(false); }
  }

  function newFile() {
    setSelectedId(null);
    setFilename("analysis.json");
    setEditorText('[\n  { "region": "West", "revenue": 120 },\n  { "region": "East", "revenue": 95 }\n]');
    setDirty(true);
  }

  async function uploadFile(file: File) {
    if (!project) return;
    setBusy(true);
    onNotice(null);
    try {
      const form = new FormData();
      form.append("project_id", project.id);
      form.append("file", file, file.name);
      const saved = await request<Artifact>("/api/artifacts", token, { method: "POST", body: form });
      await loadArtifacts();
      await openArtifact(saved);
      onNotice({ kind: "success", text: "File uploaded and stored with a SHA-256 checksum." });
    } catch (error) {
      onNotice({ kind: "error", text: error instanceof Error ? error.message : "File upload failed." });
    } finally { setBusy(false); }
  }

  async function saveRevision() {
    if (!project || !filename.trim()) return;
    if (!editableExtensions.has(extensionOf(filename))) {
      onNotice({ kind: "error", text: "Only TXT, Markdown, SQL, JSON and CSV files can be saved from the text editor." });
      return;
    }
    setBusy(true);
    try {
      const file = new File([editorText], filename, { type: "text/plain;charset=utf-8" });
      const form = new FormData();
      form.append("project_id", project.id);
      form.append("file", file, filename);
      const saved = await request<Artifact>("/api/artifacts", token, { method: "POST", body: form });
      await loadArtifacts();
      setSelectedId(saved.id);
      setDirty(false);
      onNotice({ kind: "success", text: "Saved as a new immutable file revision: " + saved.filename });
    } catch (error) {
      onNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not save file revision." });
    } finally { setBusy(false); }
  }

  async function runAgents() {
    if (!project) return;
    setBusy(true);
    try {
      const records = JSON.parse(editorText) as unknown;
      if (!Array.isArray(records) || records.length === 0 || records.length > 10000 ||
          records.some(row => row === null || Array.isArray(row) || typeof row !== "object")) {
        throw new Error("Editor content must be a JSON array containing 1–10,000 objects.");
      }
      const job = await request<Job>("/api/projects/" + encodeURIComponent(project.id) + "/jobs", token, {
        method: "POST",
        headers: { "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify({
          job_type: "multi_agent",
          payload: { records, table_name: "generated_data", dialect: "sqlite", chart_type: "auto", title: "IDE Workspace Analysis" },
          max_attempts: 3,
        }),
      });
      setConsoleJob(job);
      setConsoleLines(current => [...current, "Submitted multi-agent job " + job.id, "Worker status: " + job.status]);
      onNotice({ kind: "success", text: "Multi-agent job accepted by the durable queue." });
      onJobCreated(job);
    } catch (error) {
      onNotice({ kind: "error", text: error instanceof Error ? error.message : "Agent execution request failed." });
    } finally { setBusy(false); }
  }

  if (!project) {
    return <section className="view"><div className="view-heading"><div><div className="eyebrow">CODE + DATA WORKSPACE</div><h1>IDE <em>Workspace</em></h1><p>Create a project before managing files or running agents.</p></div></div><div className="panel ide-empty"><FolderOpen/><h2>No project selected</h2><p>Create a workspace from the main Workspace page to enable project files and durable agent runs.</p></div></section>;
  }

  const canEdit = editableExtensions.has(extensionOf(filename));
  return <section className="view ide-view">
    <div className="view-heading"><div><div className="eyebrow">CODE + DATA WORKSPACE <span>·</span> PHASE 5</div><h1>IDE <em>Workspace</em></h1><p>Project files, a text editor, specialist-agent execution and durable run output.</p></div><div className="ide-project-tag"><FolderOpen size={15}/>{project.name}</div></div>
    <div className="ide-toolbar">
      <button className="secondary-button" onClick={newFile}><FilePlus2 size={15}/> New file</button>
      <label className="secondary-button ide-upload"><Upload size={15}/> Upload<input type="file" accept=".csv,.json,.txt,.md,.sql,.pdf,.docx,.xlsx,.pptx" onChange={event => { const file = event.target.files?.[0]; if (file) void uploadFile(file); event.currentTarget.value = ""; }} disabled={busy}/></label>
      <button className="secondary-button" onClick={() => void loadArtifacts()} disabled={loading}><RefreshCw size={14}/> Refresh files</button>
      <span className="ide-toolbar-spacer"/>
      <span className={dirty ? "ide-dirty" : "ide-clean"}>{dirty ? "UNSAVED CHANGES" : "SAVED REVISION"}</span>
      <button className="secondary-button" onClick={() => void saveRevision()} disabled={busy || !dirty || !canEdit}><Save size={14}/> Save revision</button>
      <button className="ide-run-button" onClick={() => void runAgents()} disabled={busy || !canEdit}><Play size={14}/>{busy ? "Working…" : "Run specialist agents"}</button>
    </div>
    <div className="ide-layout">
      <aside className="panel ide-files"><div className="ide-pane-heading"><span>EXPLORER</span><small>{artifacts.length} FILES</small></div><div className="ide-project-root"><FolderOpen size={14}/>{project.name}</div>{loading && <small className="ide-muted">Loading files…</small>}{artifacts.map(item => <button key={item.id} className={selectedId === item.id ? "ide-file active" : "ide-file"} onClick={() => void openArtifact(item)} disabled={busy}><FileCode2 size={14}/><span>{item.filename}</span><small>{(item.size_bytes / 1024).toFixed(1)} KB</small></button>)}{!loading && !artifacts.length && <p className="ide-muted">No files yet. Create a draft or upload a project file.</p>}</aside>
      <section className="panel ide-editor"><div className="ide-pane-heading"><span>{filename}</span><small>{canEdit ? "TEXT EDITOR" : "EXTRACTED PREVIEW · READ ONLY"}</small></div><div className="ide-editor-meta"><input aria-label="File name" value={filename} onChange={event => { setFilename(event.target.value); setDirty(true); }} disabled={!canEdit}/><span>{editorText.split("\n").length} lines</span></div><textarea className="ide-code-editor" spellCheck={false} value={editorText} onChange={event => { setEditorText(event.target.value); setDirty(true); }} readOnly={!canEdit} aria-label="Project file editor"/><div className="ide-editor-foot"><span>{selectedId ? "Artifact " + selectedId.slice(0, 8) : "New local draft"}</span><span>{new TextEncoder().encode(editorText).length.toLocaleString()} bytes</span></div></section>
      <section className="panel ide-console"><div className="ide-pane-heading"><span><TerminalSquare size={14}/> EXECUTION CONSOLE</span><small>{consoleJob?.status?.toUpperCase() ?? "READY"}</small></div><div className="ide-console-body">{consoleLines.map((line, index) => <pre key={index}>{line}</pre>)}</div>{consoleJob && <div className="ide-console-job"><span>{consoleJob.id.slice(0, 12)}</span><strong>{consoleJob.status}</strong><span>{consoleJob.progress}%</span></div>}<p className="ide-console-note">No arbitrary shell access is exposed in the browser. Agent runs execute through the authenticated, durable worker queue.</p></section>
    </div>
  </section>;
}
