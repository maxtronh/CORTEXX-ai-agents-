import { useCallback, useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { IDEWorkspace } from "./IDEWorkspace";
import {
  Activity, ArrowDownToLine, Bot, ChevronDown, CircleAlert, CircleCheck,
  Clock3, Command, Database, FileCode2, FolderKanban, LayoutDashboard, LogOut,
  Menu, MessageSquare, Plus, RefreshCw, Send, ShieldCheck, Square,
  TerminalSquare, Workflow, X,
} from "lucide-react";

type User = { id: string; email: string; display_name: string; role: string };
type Session = { access_token: string; refresh_token: string; expires_in: number; user: User };
type Agent = { id: string; name: string; domain: string; status: "implemented" | "planned" };
type Registry = { total: number; implemented: number; agents: Agent[] };
type Model = { name: string; size: number | null; modified_at?: string | null };
type ChatMessage = { id?: string; role: "user" | "assistant"; content: string; created_at?: string };
type ChatSession = { id: string; title: string; project_id: string | null; status: string; created_at: string; updated_at: string };
type ChatSessionDetail = ChatSession & { messages: ChatMessage[] };
type Project = { id: string; name: string; status: string };
type Job = {
  id: string; project_id: string; job_type: string; status: string;
  payload: Record<string, unknown>; result: Record<string, unknown> | null;
  error_code: string | null; error_message: string | null; attempt_count: number;
  max_attempts: number; progress: number; created_at: string; updated_at: string;
  started_at: string | null; completed_at: string | null;
};
type JobEvent = {
  id: number;
  job_id: string;
  event_type: string;
  payload: Record<string, unknown>;
  created_at: string;
};
type Notice = { kind: "error" | "success" | "info"; text: string };

const apiBase = (import.meta.env.VITE_CONTROL_API_URL ?? "http://localhost:3000").replace(/\/$/, "");
const refreshKey = "timelore.refresh-token";
const navItems = [
  { id: "workspace", label: "Workspace", icon: LayoutDashboard },
  { id: "ide", label: "IDE Workspace", icon: FileCode2 },
  { id: "chat", label: "AI Chat", icon: MessageSquare },
  { id: "agents", label: "Agent registry", icon: Bot },
  { id: "runs", label: "Task runs", icon: Activity },
] as const;

async function api<T>(path: string, token?: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${apiBase}${path}`, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const raw = await response.text();
  let data: unknown = null;
  if (raw) { try { data = JSON.parse(raw); } catch { data = { detail: raw }; } }
  if (!response.ok) {
    const body = data as { detail?: string; message?: string };
    throw new Error(body?.detail ?? body?.message ?? `Request failed (${response.status})`);
  }
  return data as T;
}

function statusTone(status: string) {
  if (["completed", "succeeded"].includes(status)) return "good";
  if (["failed", "cancelled"].includes(status)) return "bad";
  if (["running"].includes(status)) return "live";
  return "queued";
}

export default function App() {
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [authReady, setAuthReady] = useState(false);
  const [registry, setRegistry] = useState<Registry | null>(null);
  const [models, setModels] = useState<Model[]>([]);
  const [selectedModel, setSelectedModel] = useState("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatSessions, setChatSessions] = useState<ChatSession[]>([]);
  const [currentChatSessionId, setCurrentChatSessionId] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const [project, setProject] = useState<Project | null>(null);
  const [projectName, setProjectName] = useState("My first workspace");
  const [taskText, setTaskText] = useState("");
  const [taskRows, setTaskRows] = useState('[{"name":"Ada","score":92},{"name":"Linus","score":88},{"name":"Ada","score":92}]');
  const [jobs, setJobs] = useState<Job[]>([]);
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const [jobEvents, setJobEvents] = useState<JobEvent[]>([]);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [activeNav, setActiveNav] = useState<(typeof navItems)[number]["id"]>("workspace");
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const selected = jobs.find(job => job.id === selectedJob) ?? jobs[0] ?? null;

  const applySession = useCallback((session: Session) => {
    setToken(session.access_token);
    setUser(session.user);
    sessionStorage.setItem(refreshKey, session.refresh_token);
  }, []);

  const refreshSession = useCallback(async () => {
    const refreshToken = sessionStorage.getItem(refreshKey);
    if (!refreshToken) { setAuthReady(true); return; }
    try {
      const session = await api<Session>("/api/auth/refresh", undefined, {
        method: "POST", body: JSON.stringify({ refresh_token: refreshToken }),
      });
      applySession(session);
    } catch {
      sessionStorage.removeItem(refreshKey);
      setToken(""); setUser(null);
    } finally { setAuthReady(true); }
  }, [applySession]);

  useEffect(() => { void refreshSession(); }, [refreshSession]);

  const loadRegistry = useCallback(async () => {
    try {
      const data = await api<Registry>("/api/agents");
      setRegistry(data);
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Agent registry unavailable." });
    }
  }, []);

  const loadModels = useCallback(async () => {
    try {
      const data = await api<{ provider: string; available: boolean; models: Model[] }>("/api/models", token);
      setModels(data.models);
      setSelectedModel(current => current || data.models[0]?.name || "");
      if (!data.models.length) setNotice({ kind: "info", text: "Ollama is connected but no models are installed. Pull a model into the Ollama service to enable chat." });
    } catch (error) {
      setModels([]);
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Ollama model service is unavailable." });
    }
  }, [token]);

  const loadChatSessions = useCallback(async () => {
    try {
      const data = await api<ChatSession[]>("/api/workbench/sessions", token);
      setChatSessions(data);
      setCurrentChatSessionId(current => current ?? data[0]?.id ?? null);
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not load chat history." });
    }
  }, [token]);

  const loadProjects = useCallback(async () => {
    try {
      const data = await api<Project[]>("/api/projects", token);
      setProject(current => current ?? data[0] ?? null);
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not load projects." });
    }
  }, [token]);

  const loadJobs = useCallback(async () => {
    try {
      const data = await api<Job[]>("/api/jobs?limit=100", token);
      setJobs(data);
      setSelectedJob(current => current ?? data[0]?.id ?? null);
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not load job history." });
    }
  }, [token]);

  useEffect(() => {
    if (token) {
      void loadRegistry();
      void loadModels();
      void loadChatSessions();
      void loadJobs();
      void loadProjects();
    }
  }, [token, loadRegistry, loadModels, loadChatSessions, loadJobs, loadProjects]);

  useEffect(() => {
    if (!token || !currentChatSessionId) { setChatMessages([]); return; }
    let active = true;
    void api<ChatSessionDetail>(`/api/workbench/sessions/${encodeURIComponent(currentChatSessionId)}`, token)
      .then(data => { if (active) setChatMessages(data.messages); })
      .catch(error => { if (active) setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not load conversation." }); });
    return () => { active = false; };
  }, [token, currentChatSessionId]);

  const rememberJob = useCallback((job: Job) => {
    setJobs(current => [job, ...current.filter(item => item.id !== job.id)].slice(0, 20));
    setSelectedJob(job.id);
  }, []);

  useEffect(() => {
    if (!token) return;
    const refreshJobs = async () => {
      const ids = jobs.map(job => job.id);
      if (!ids.length) return;
      const updates = await Promise.all(ids.map(async id => {
        try { return await api<Job>(`/api/jobs/${encodeURIComponent(id)}`, token); }
        catch { return null; }
      }));
      setJobs(current => {
        const byId = new Map(updates.filter(Boolean).map(job => [job!.id, job!]));
        return current.map(job => byId.get(job.id) ?? job);
      });
    };
    const timer = window.setInterval(() => { void refreshJobs(); }, 4000);
    return () => window.clearInterval(timer);
  }, [token, jobs.map(job => job.id).join("|")]);

  useEffect(() => {
    if (!token || !selectedJob) {
      setJobEvents([]);
      setEventsError(null);
      return;
    }
    const controller = new AbortController();
    let lastEventId = 0;
    let finished = false;
    setJobEvents([]);
    setEventsError(null);

    const waitBeforeReconnect = () => new Promise(resolve => window.setTimeout(resolve, 1500));
    const consumeBlock = (block: string) => {
      let eventName = "message";
      let eventId = "";
      const dataLines: string[] = [];
      for (const line of block.split(/\r?\n/)) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("id:")) eventId = line.slice(3).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (eventName === "job.terminal") {
        finished = true;
        return;
      }
      if (!dataLines.length) return;
      const event = JSON.parse(dataLines.join("\n")) as JobEvent;
      const parsedId = Number(eventId || event.id);
      if (Number.isSafeInteger(parsedId) && parsedId > 0) lastEventId = Math.max(lastEventId, parsedId);
      if (typeof event.id !== "number" || typeof event.event_type !== "string") return;
      setJobEvents(current => [
        ...current.filter(item => item.id !== event.id),
        event,
      ].sort((left, right) => left.id - right.id).slice(-100));
      if (["job.completed", "job.failed", "job.cancelled"].includes(eventName)) finished = true;
    };

    const connect = async () => {
      while (!controller.signal.aborted && !finished) {
        try {
          const headers = new Headers({ Authorization: `Bearer ${token}` });
          if (lastEventId > 0) headers.set("Last-Event-ID", String(lastEventId));
          const response = await fetch(
            `${apiBase}/api/jobs/${encodeURIComponent(selectedJob)}/events`,
            { headers, signal: controller.signal },
          );
          if (!response.ok) {
            const message = `Event stream failed (${response.status})`;
            if ([401, 403, 404, 422].includes(response.status)) {
              setEventsError(message);
              finished = true;
              break;
            }
            throw new Error(message);
          }
          setEventsError(null);
          if (!response.body) throw new Error("Job event stream is unavailable.");
          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";
          try {
            while (!controller.signal.aborted && !finished) {
              const next = await reader.read();
              if (next.done) break;
              buffer += decoder.decode(next.value, { stream: true });
              const blocks = buffer.split("\n\n");
              buffer = blocks.pop() ?? "";
              for (const block of blocks) consumeBlock(block);
            }
            buffer += decoder.decode();
            if (buffer.trim() && !finished) consumeBlock(buffer);
          } finally {
            reader.releaseLock();
          }
          if (!finished && !controller.signal.aborted) await waitBeforeReconnect();
        } catch (error) {
          if (controller.signal.aborted) break;
          setEventsError(error instanceof Error ? error.message : "Job event stream disconnected.");
          await waitBeforeReconnect();
        }
      }
    };
    void connect();
    return () => controller.abort();
  }, [token, selectedJob]);

  async function submitAuth(event: FormEvent) {
    event.preventDefault(); setAuthBusy(true); setNotice(null);
    try {
      const body = authMode === "register"
        ? { email: authEmail, password: authPassword, display_name: displayName }
        : { email: authEmail, password: authPassword };
      const session = await api<Session>(`/api/auth/${authMode}`, undefined, { method: "POST", body: JSON.stringify(body) });
      applySession(session);
      setAuthPassword("");
      setNotice({ kind: "success", text: authMode === "register" ? "Account created and signed in." : "Signed in successfully." });
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Authentication failed." });
    } finally { setAuthBusy(false); setAuthReady(true); }
  }

  async function logout() {
    const refreshToken = sessionStorage.getItem(refreshKey);
    try {
      if (refreshToken) await api("/api/auth/logout", undefined, { method: "POST", body: JSON.stringify({ refresh_token: refreshToken }) });
    } catch { /* Local credentials are cleared even if the API is unavailable. */ }
    sessionStorage.removeItem(refreshKey); setToken(""); setUser(null); setProject(null); setJobs([]); setSelectedJob(null); setChatSessions([]); setCurrentChatSessionId(null); setChatMessages([]);
  }

  async function createProject(event: FormEvent) {
    event.preventDefault(); setBusy(true); setNotice(null);
    try {
      const created = await api<Project>("/api/projects", token, { method: "POST", body: JSON.stringify({ name: projectName.trim() }) });
      setProject(created);
      setNotice({ kind: "success", text: `Workspace “${created.name}” created in PostgreSQL.` });
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Workspace creation failed." });
    } finally { setBusy(false); }
  }

  async function submitTask(event: FormEvent) {
    event.preventDefault();
    if (!project) { setNotice({ kind: "error", text: "Create a workspace before submitting a task." }); return; }
    setBusy(true); setNotice(null);
    try {
      const records = JSON.parse(taskRows) as unknown;
      if (!Array.isArray(records) || records.length === 0 || records.some(row => row === null || Array.isArray(row) || typeof row !== "object")) {
        throw new Error("Input must be a non-empty JSON array of objects.");
      }
      const idempotencyKey = crypto.randomUUID();
      const job = await api<Job>(`/api/projects/${encodeURIComponent(project.id)}/jobs`, token, {
        method: "POST",
        headers: { "Idempotency-Key": idempotencyKey },
        body: JSON.stringify({ job_type: "data_quality", payload: { records, source_name: "timelore-workbench.json", description: taskText.trim() }, max_attempts: 3 }),
      });
      rememberJob(job);
      setTaskText("");
      setNotice({ kind: "success", text: "Data-quality job accepted and persisted. Worker execution is tracked below." });
      setActiveNav("runs");
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Task submission failed." });
    } finally { setBusy(false); }
  }

  async function createChatSession() {
    try {
      const created = await api<ChatSession>("/api/workbench/sessions", token, {
        method: "POST",
        body: JSON.stringify({ title: "New chat", project_id: project?.id ?? null }),
      });
      setChatSessions(current => [created, ...current.filter(item => item.id !== created.id)]);
      setCurrentChatSessionId(created.id);
      setChatMessages([]);
      setActiveNav("chat");
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not create chat session." });
    }
  }

  async function sendChat(event: FormEvent) {
    event.preventDefault();
    const prompt = chatInput.trim();
    if (!prompt || !selectedModel || chatBusy) return;
    setChatInput("");
    setChatBusy(true);
    setNotice(null);
    let streamingMessageId: string | null = null;
    try {
      let sessionId = currentChatSessionId;
      if (!sessionId) {
        const created = await api<ChatSession>("/api/workbench/sessions", token, {
          method: "POST",
          body: JSON.stringify({ title: "New chat", project_id: project?.id ?? null }),
        });
        sessionId = created.id;
        setChatSessions(current => [created, ...current]);
        setCurrentChatSessionId(created.id);
      }
      const outgoing = [...chatMessages, { role: "user" as const, content: prompt }].slice(-20);
      const savedUserMessage = await api<ChatMessage>(
        "/api/workbench/sessions/" + encodeURIComponent(sessionId) + "/messages",
        token,
        { method: "POST", body: JSON.stringify({ role: "user", content: prompt }) },
      );
      setChatMessages(current => [...current, savedUserMessage].slice(-40));

      const placeholderId = "stream-" + crypto.randomUUID();
      streamingMessageId = placeholderId;
      const placeholder: ChatMessage = {
        id: placeholderId,
        role: "assistant",
        content: "Connecting to Ollama…",
      };
      setChatMessages(current => [...current, placeholder].slice(-40));

      const response = await fetch(apiBase + "/api/models/chat/stream", {
        method: "POST",
        headers: {
          Authorization: "Bearer " + token,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          model: selectedModel,
          messages: outgoing.slice(-16),
          temperature: 0.2,
          num_predict: 1024,
        }),
      });
      if (!response.ok) {
        const raw = await response.text();
        let detail = "Model stream request failed (" + response.status + ")";
        try {
          const payload = JSON.parse(raw) as { detail?: string; message?: string };
          detail = payload.detail ?? payload.message ?? detail;
        } catch { if (raw) detail = raw; }
        throw new Error(detail);
      }
      if (!response.body) throw new Error("Streaming response body is unavailable.");

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let assistantContent = "";
      let streamCompleted = false;
      const processLine = (line: string) => {
        if (!line.trim()) return;
        const chunk = JSON.parse(line) as { content?: string; done?: boolean; error?: string };
        if (chunk.error) throw new Error(chunk.error);
        if (typeof chunk.content === "string" && chunk.content) {
          assistantContent += chunk.content;
          setChatMessages(current => current.map(message =>
            message.id === streamingMessageId ? { ...message, content: assistantContent } : message,
          ));
        }
        if (chunk.done === true) streamCompleted = true;
      };

      try {
        while (true) {
          const next = await reader.read();
          if (next.done) break;
          buffer += decoder.decode(next.value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";
          for (const line of lines) processLine(line);
        }
        buffer += decoder.decode();
        if (buffer.trim()) processLine(buffer);
      } catch (streamError) {
        await reader.cancel(streamError).catch(() => undefined);
        throw streamError;
      } finally {
        reader.releaseLock();
      }
      if (!streamCompleted) throw new Error("Model stream ended before completion.");
      if (!assistantContent.trim()) throw new Error("Model returned an empty response.");

      const savedAssistantMessage = await api<ChatMessage>(
        "/api/workbench/sessions/" + encodeURIComponent(sessionId) + "/messages",
        token,
        { method: "POST", body: JSON.stringify({ role: "assistant", content: assistantContent }) },
      );
      setChatMessages(current => current.map(message =>
        message.id === streamingMessageId ? savedAssistantMessage : message,
      ));
      streamingMessageId = null;
      await loadChatSessions();
    } catch (error) {
      if (streamingMessageId) {
        setChatMessages(current => current.filter(message => message.id !== streamingMessageId));
      }
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Model stream failed. Your user message remains saved in this session." });
    } finally {
      setChatBusy(false);
    }
  }

  async function cancelJob(job: Job) {
    try {
      const updated = await api<Job>(`/api/jobs/${encodeURIComponent(job.id)}`, token, { method: "DELETE" });
      rememberJob(updated);
      setNotice({ kind: "info", text: "Cancellation request sent to the durable job service." });
    } catch (error) {
      setNotice({ kind: "error", text: error instanceof Error ? error.message : "Could not cancel task." });
    }
  }

  if (!authReady) return <div className="boot-screen"><div className="brand-symbol"><Command/></div><span>RESTORING SECURE SESSION</span></div>;
  if (!user || !token) return <AuthScreen mode={authMode} setMode={setAuthMode} email={authEmail} setEmail={setAuthEmail} password={authPassword} setPassword={setAuthPassword} displayName={displayName} setDisplayName={setDisplayName} busy={authBusy} notice={notice} onSubmit={submitAuth}/>;

  return <div className="app-shell">
    <aside className={`sidebar ${sidebarOpen ? "open" : ""}`}>
      <div className="brand-lockup"><div className="brand-symbol"><Command size={19}/></div><div><strong>TIMELORE</strong><small>AI SYSTEM</small></div><button className="mobile-close" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"><X size={17}/></button></div>
      <div className="workspace-switch"><span className="switch-icon"><FolderKanban size={15}/></span><div><small>ACTIVE WORKSPACE</small><strong>{project?.name ?? "No workspace selected"}</strong></div><ChevronDown size={14}/></div>
      <div className="nav-caption">WORKSPACE</div>
      <nav>{navItems.map(item => <button key={item.id} className={activeNav === item.id ? "nav-item active" : "nav-item"} onClick={() => { setActiveNav(item.id); setSidebarOpen(false); }}><item.icon size={17}/>{item.label}{item.id === "runs" && jobs.length > 0 && <span className="nav-count">{jobs.length}</span>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="connection-state"><i/> API CONNECTION <span>AUTHENTICATED</span></div><div className="user-card"><div className="avatar">{(user.display_name || user.email).slice(0,1).toUpperCase()}</div><div className="user-meta"><strong>{user.display_name || user.email}</strong><small>{user.role} · {user.email}</small></div><button onClick={() => void logout()} aria-label="Sign out"><LogOut size={16}/></button></div></div>
    </aside>
    {sidebarOpen && <button className="mobile-scrim" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"/>}
    <main className="main-area">
      <header className="workspace-topbar"><button className="mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu/></button><div className="breadcrumbs"><span>TIMELORE</span><b>/</b><strong>{navItems.find(item => item.id === activeNav)?.label}</strong></div><div className="topbar-right"><span className="online-pill"><i/> SERVICES CONNECTED</span><button className="icon-button" onClick={() => void loadRegistry()} aria-label="Refresh services"><RefreshCw size={16}/></button></div></header>
      {notice && <div className={`notice ${notice.kind}`}>{notice.kind === "error" ? <CircleAlert size={16}/> : <CircleCheck size={16}/>}<span>{notice.text}</span><button onClick={() => setNotice(null)} aria-label="Dismiss notice"><X size={14}/></button></div>}
      {activeNav === "workspace" && <section className="view">
        <div className="view-heading"><div><div className="eyebrow">AGENTIC DEVELOPMENT ENVIRONMENT <span>·</span> PHASE 1</div><h1>What are we <em>building today?</em></h1><p>Plan work, dispatch supported jobs, and inspect real execution state from one workspace.</p></div><div className="heading-mark"><Command size={24}/><span>WORKBENCH / 01</span></div></div>
        <div className="overview-grid">
          <div className="overview-card"><div className="overview-icon"><Bot/></div><small>REGISTERED AGENTS</small><strong>{registry?.total ?? "—"}</strong><span>{registry ? `${registry.implemented} implemented · ${registry.total-registry.implemented} planned` : "Loading registry…"}</span></div>
          <div className="overview-card"><div className="overview-icon"><Workflow/></div><small>SUPPORTED JOB TYPES</small><strong>02</strong><span>Data quality · Multi-agent workflow</span></div>
          <div className="overview-card"><div className="overview-icon"><Database/></div><small>DURABLE TASKS</small><strong>{jobs.length}</strong><span>Persisted in PostgreSQL</span></div>
          <div className="overview-card"><div className="overview-icon"><ShieldCheck/></div><small>IDENTITY</small><strong>SECURE</strong><span>JWT access · rotating refresh</span></div>
        </div>
        {!project ? <form className="create-workspace panel" onSubmit={createProject}>
          <div className="section-kicker">GET STARTED / 01</div><h2>Create your first workspace</h2><p>Projects are created through the authenticated API and persisted in PostgreSQL.</p>
          <div className="inline-form"><input value={projectName} onChange={e => setProjectName(e.target.value)} maxLength={200} minLength={1} aria-label="Workspace name" required/><button disabled={busy || !projectName.trim()}><Plus size={16}/> Create workspace</button></div>
        </form> : <div className="workbench-grid">
          <section className="panel composer-panel">
            <div className="panel-title"><div><span className="section-kicker">TASK COMPOSER / 02</span><h2>Dispatch a data task</h2></div><span className="available-tag"><i/> AVAILABLE</span></div>
            <p className="panel-description">Submit a structured dataset to the durable data-quality worker. The current durable worker executes the supported data-quality job type; natural-language agent execution remains in development.</p>
            <form onSubmit={submitTask}>
              <label className="field-label">TASK DESCRIPTION <span>OPTIONAL CONTEXT</span></label>
              <textarea value={taskText} onChange={e => setTaskText(e.target.value)} rows={2} placeholder="e.g. Profile this dataset, identify duplicates and missing values…"/>
              <div className="field-head"><label className="field-label">INPUT RECORDS <span>JSON ARRAY</span></label><button type="button" className="text-button" onClick={() => setTaskRows('[{"name":"Ada","score":92},{"name":"Linus","score":88},{"name":"Ada","score":92}]')}>Load sample payload</button></div>
              <textarea className="code-input" value={taskRows} onChange={e => setTaskRows(e.target.value)} rows={7} spellCheck={false} aria-label="JSON records"/>
              <div className="composer-footer"><span><Database size={14}/> PostgreSQL + Redis Streams</span><button disabled={busy || !taskRows.trim()}><Send size={15}/> {busy ? "Submitting…" : "Submit task"}</button></div>
            </form>
          </section>
          <section className="panel activity-panel">
            <div className="panel-title"><div><span className="section-kicker">EXECUTION / 03</span><h2>Recent runs</h2></div><button className="icon-button" onClick={() => setActiveNav("runs")} aria-label="View all runs"><ArrowDownToLine size={16}/></button></div>
            {jobs.length ? <div className="run-list">{jobs.slice(0,5).map(job => <button key={job.id} className="run-row" onClick={() => {setSelectedJob(job.id);setActiveNav("runs");}}><span className={`run-dot ${statusTone(job.status)}`}/><span className="run-info"><strong>Data quality analysis</strong><small>{job.id.slice(0,8)} · {new Date(job.created_at).toLocaleString()}</small></span><Status status={job.status}/></button>)}</div> : <EmptyState icon={<Activity/>} title="No task runs yet" body="Submitted jobs will appear here with live status and results."/>}
          </section>
        </div>}
      </section>}
      {activeNav === "ide" && <IDEWorkspace
        token={token}
        project={project}
        onNotice={setNotice}
        onJobCreated={job => { rememberJob(job); }}
      />}
      {activeNav === "chat" && <section className="view chat-view">
        <div className="view-heading"><div><div className="eyebrow">LOCAL MODEL WORKSPACE <span>·</span> OLLAMA PROVIDER</div><h1>Talk to your <em>models</em></h1><p>Authenticated requests go through the NestJS gateway to the Ollama provider. Chat sessions and messages are persisted in PostgreSQL and scoped to your account.</p></div></div>
        <section className="panel chat-panel">
          <div className="panel-title"><div><span className="section-kicker">PERSISTENT MODEL SESSION</span><h2>Assistant chat</h2></div><div className="model-picker"><label htmlFor="chat-session-select">SESSION</label><select id="chat-session-select" value={currentChatSessionId ?? ""} onChange={e => setCurrentChatSessionId(e.target.value || null)}><option value="">New session</option>{chatSessions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}</select><button className="secondary-button" type="button" onClick={() => void createChatSession()}><Plus size={14}/> New chat</button><label htmlFor="model-select">MODEL</label><select id="model-select" value={selectedModel} onChange={e => setSelectedModel(e.target.value)}><option value="">Select installed model</option>{models.map(model => <option key={model.name} value={model.name}>{model.name}</option>)}</select><button className="icon-button" onClick={() => void loadModels()} aria-label="Refresh installed models"><RefreshCw size={15}/></button></div></div>
          {!models.length ? <EmptyState icon={<Bot/>} title="No Ollama model available" body="Start the optional models profile and install a model. The UI will not simulate a response while the provider is offline."/> :
            <div className="chat-thread">{chatMessages.length ? chatMessages.map((message,index) => <div className={`chat-message ${message.role}`} key={message.id ?? index}><span>{message.role==="user"?"YOU":"TIMELORE"}</span><p>{message.content}</p></div>) : <EmptyState icon={<MessageSquare/>} title="Start a conversation" body="Choose an installed local model and send a prompt. Responses are generated by Ollama, not canned demo text."/>}</div>}
          <form className="chat-composer" onSubmit={sendChat}><textarea value={chatInput} onChange={e=>setChatInput(e.target.value)} rows={2} maxLength={8000} placeholder={models.length?"Ask your local model…":"Install a model to enable chat."} disabled={!models.length || chatBusy}/><button disabled={!models.length || !chatInput.trim() || chatBusy}><Send size={15}/>{chatBusy?"Generating…":"Send"}</button></form>
          <div className="chat-foot"><span><i/> {models.length} installed model{models.length===1?"":"s"}</span><span>MAX OUTPUT 2,048 TOKENS · LIVE STREAM · PERSISTED HISTORY</span></div>
        </section>
      </section>}
      {activeNav === "agents" && <section className="view">
        <div className="view-heading"><div><div className="eyebrow">CAPABILITY REGISTRY</div><h1>Specialist <em>agents</em></h1><p>Registry status is read from the running AI service; planned roles are not presented as executable.</p></div></div>
        <div className="registry-summary"><strong>{registry?.implemented ?? "—"} <small>/ {registry?.total ?? "—"}</small></strong><span>implemented handlers in current registry</span><button onClick={() => void loadRegistry()} className="secondary-button"><RefreshCw size={15}/> Refresh registry</button></div>
        <div className="agent-grid">{(registry?.agents ?? []).map(agent => <div className="agent-card" key={agent.id}><div className="agent-card-top"><span>{agent.id}</span><Status status={agent.status}/></div><Bot size={21}/><h3>{agent.name}</h3><p>{agent.domain}</p><small>{agent.status === "implemented" ? "Handler registered" : "Planned capability · not executable"}</small></div>)}</div>
        {!registry && <EmptyState icon={<Bot/>} title="Registry unavailable" body="Check the AI engine and gateway health, then refresh."/>}
      </section>}
      {activeNav === "runs" && <section className="view">
        <div className="view-heading"><div><div className="eyebrow">DURABLE EXECUTION</div><h1>Task <em>runs</em></h1><p>Refreshes job state from the authenticated job API every four seconds.</p></div></div>
        <div className="runs-layout"><section className="panel all-runs"><div className="panel-title"><div><span className="section-kicker">JOB HISTORY</span><h2>Tracked jobs</h2></div><span className="muted-count">{jobs.length} stored</span></div>{jobs.length ? jobs.map(job => <button className={selected?.id===job.id ? "run-row selected" : "run-row"} key={job.id} onClick={() => setSelectedJob(job.id)}><span className={`run-dot ${statusTone(job.status)}`}/><span className="run-info"><strong>Data quality · {job.id.slice(0,8)}</strong><small>{new Date(job.created_at).toLocaleString()}</small></span><Status status={job.status}/></button>) : <EmptyState icon={<Clock3/>} title="No jobs yet" body="Create a workspace and submit a data-quality task to start."/>}</section>
          <section className="panel job-detail">{selected ? <><div className="panel-title"><div><span className="section-kicker">RUN INSPECTOR</span><h2>{selected.id.slice(0,13)}…</h2></div><Status status={selected.status}/></div><div className="job-progress"><div><span>PROGRESS</span><strong>{selected.progress}%</strong></div><div className="progress-track"><i style={{width:`${selected.progress}%`}}/></div></div><div className="detail-grid"><Detail label="JOB TYPE" value={selected.job_type}/><Detail label="ATTEMPT" value={`${selected.attempt_count} / ${selected.max_attempts}`}/><Detail label="CREATED" value={new Date(selected.created_at).toLocaleString()}/><Detail label="COMPLETED" value={selected.completed_at ? new Date(selected.completed_at).toLocaleString() : "—"}/></div><div className="job-event-panel"><div className="field-head"><strong>EXECUTION TIMELINE</strong><span>{jobEvents.length} events</span></div>{eventsError && <p className="job-event-error">{eventsError}</p>}{jobEvents.length ? <ol className="job-event-list">{jobEvents.map(event => <li key={event.id}><span className="job-event-dot"/><div><strong>{event.event_type.replaceAll(".", " ")}</strong><small>{new Date(event.created_at).toLocaleString()}</small></div></li>)}</ol> : <p className="job-event-empty">Waiting for persisted worker events…</p>}</div>{selected.error_message && <div className="job-error"><CircleAlert size={15}/><span>{selected.error_code}: {selected.error_message}</span></div>}{selected.result && <div className="result-block"><div className="field-head"><strong>WORKER RESULT</strong><button className="text-button" onClick={() => navigator.clipboard.writeText(JSON.stringify(selected.result,null,2))}>Copy JSON</button></div><pre>{JSON.stringify(selected.result,null,2)}</pre></div>}{["queued","running"].includes(selected.status) && <button className="cancel-button" onClick={() => void cancelJob(selected)}><Square size={14}/> Request cancellation</button>}</> : <EmptyState icon={<FileCode2/>} title="Select a run" body="Choose a task from the history to inspect its status, output, or errors."/>}</section></div>
      </section>}
      <footer className="main-footer"><span>TIMELORE AI SYSTEM <b>·</b> STREAMING AGENT WORKSPACE</span><span><TerminalSquare size={13}/> CONNECTED TO LIVE API</span></footer>
    </main>
  </div>;
}

function AuthScreen({mode,setMode,email,setEmail,password,setPassword,displayName,setDisplayName,busy,notice,onSubmit}:{
  mode:"login"|"register";setMode:(mode:"login"|"register")=>void;email:string;setEmail:(v:string)=>void;
  password:string;setPassword:(v:string)=>void;displayName:string;setDisplayName:(v:string)=>void;
  busy:boolean;notice:Notice|null;onSubmit:(event:FormEvent)=>void;
}) {
  return <div className="auth-screen"><div className="auth-glow"/><div className="auth-brand"><div className="brand-symbol"><Command/></div><div><strong>TIMELORE</strong><small>AI SYSTEM</small></div></div><form className="auth-card" onSubmit={onSubmit}><div className="section-kicker">SECURE WORKSPACE ACCESS</div><h1>{mode==="login"?"Welcome back.":"Create your account."}</h1><p>{mode==="login"?"Sign in to open your agentic development environment.":"Your account is secured by the identity service."}</p>{notice && <div className={`notice ${notice.kind}`}>{notice.text}</div>}{mode==="register" && <label>DISPLAY NAME<input value={displayName} onChange={e=>setDisplayName(e.target.value)} maxLength={120} autoComplete="name"/></label>}<label>EMAIL ADDRESS<input type="email" value={email} onChange={e=>setEmail(e.target.value)} required autoComplete="email"/></label><label>PASSWORD<input type="password" value={password} onChange={e=>setPassword(e.target.value)} required minLength={12} maxLength={1024} autoComplete={mode==="login"?"current-password":"new-password"}/><small>Minimum 12 characters.</small></label><button className="auth-submit" disabled={busy}>{busy?"Please wait…":mode==="login"?"Sign in":"Create account"}</button><button type="button" className="auth-switch" onClick={()=>setMode(mode==="login"?"register":"login")}>{mode==="login"?"New to TIMELORE? Create an account":"Already registered? Sign in"}</button></form><div className="auth-foot">IDENTITY SERVICE · JWT ACCESS · ROTATING REFRESH TOKENS</div></div>;
}
function Status({status}:{status:string}) { return <span className={`status-badge ${statusTone(status)}`}>{status.replaceAll("_"," ")}</span>; }
function EmptyState({icon,title,body}:{icon:ReactNode;title:string;body:string}) { return <div className="empty-state"><div>{icon}</div><strong>{title}</strong><p>{body}</p></div>; }
function Detail({label,value}:{label:string;value:string}) { return <div className="detail-item"><small>{label}</small><strong>{value}</strong></div>; }
