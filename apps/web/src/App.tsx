import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Activity, Bot, Boxes, CheckCircle2, Database, FileSpreadsheet, Gauge, RefreshCw, Server, UploadCloud } from "lucide-react";

type Agent = { id: string; name: string; domain: string; status: "implemented" | "planned" };
type Registry = { total: number; implemented: number; agents: Agent[] };
type Profile = { rows: number; columns: number; duplicate_rows: number; memory_bytes: number; fields: Array<{name:string;dtype:string;missing_pct:number}> };
type UploadResult = { workspace_id: string; filename: string; profile: Profile };
const controlUrl = import.meta.env.VITE_CONTROL_API_URL ?? "http://localhost:3000";
const aiUrl = import.meta.env.VITE_AI_API_URL ?? "http://localhost:8001";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { message?: string; detail?: string } | null;
    throw new Error(payload?.detail ?? payload?.message ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export default function App() {
  const [registry, setRegistry] = useState<Registry | null>(null);
  const [dataset, setDataset] = useState<UploadResult | null>(null);
  const [message, setMessage] = useState("Select a CSV or XLSX file to begin.");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function loadRegistry() {
    try { setRegistry(await request<Registry>(`${controlUrl}/api/agents`)); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load agent registry"); }
  }
  useEffect(() => { void loadRegistry(); }, []);
  async function upload(file?: File) {
    if (!file) return;
    setBusy(true); setError(""); setMessage("Uploading and profiling dataset…");
    try {
      const form = new FormData(); form.append("file", file);
      const result = await request<UploadResult>(`${aiUrl}/legacy/api/upload`, { method: "POST", body: form });
      setDataset(result); setMessage(`Profile ready · ${result.filename}`);
    } catch (e) { setError(e instanceof Error ? e.message : "Upload failed"); setMessage("Upload failed"); }
    finally { setBusy(false); }
  }
  async function runAction(path: string, method = "POST") {
    if (!dataset) return;
    setBusy(true); setError("");
    try {
      await request<Record<string, unknown>>(`${aiUrl}/legacy/api/workspaces/${dataset.workspace_id}/${path}`, { method });
      setMessage(`${path} completed`);
    } catch (e) { setError(e instanceof Error ? e.message : "Operation failed"); }
    finally { setBusy(false); }
  }
  const profile = dataset?.profile;
  const percent = registry ? Math.round(registry.implemented / Math.max(registry.total, 1) * 100) : 0;
  return <div className="shell">
    <header className="topbar"><div className="brand"><div className="brand-mark"><Boxes size={20}/></div><div><strong>CORTEXX</strong><span>AI WORKFORCE</span></div></div><div className="system-state"><i/> SYSTEM OVERVIEW <span>PHASE 1 MIGRATION</span></div></header>
    <main>
      <section className="hero"><div className="eyebrow">DATA OPERATIONS PLATFORM <span>·</span> 0.2.0</div><h1>From raw data<br/><em>to reliable intelligence.</em></h1><p>One workspace for data ingestion, quality, analytics and specialist-agent workflows. Deterministic processing remains available without an LLM.</p></section>
      {error && <div className="error"><strong>Connection notice</strong><span>{error}</span></div>}
      <section className="metrics">
        <Metric icon={<Bot/>} label="AGENT CATALOG" value={registry ? String(registry.total).padStart(2,"0") : "—"} detail="Specialist definitions"/>
        <Metric icon={<CheckCircle2/>} label="IMPLEMENTED" value={registry ? String(registry.implemented).padStart(2,"0") : "—"} detail={`${percent}% of catalog`}/>
        <Metric icon={<Database/>} label="DATA ENGINE" value="FASTAPI" detail="Compatibility facade"/>
        <Metric icon={<Gauge/>} label="EXECUTION MODE" value="HYBRID" detail="Rules + optional local AI"/>
      </section>
      <div className="workspace-grid">
        <section className="panel intake">
          <div className="panel-head"><div><span className="step">01 / INGESTION</span><h2>Dataset workspace</h2></div><FileSpreadsheet/></div>
          <label className="dropzone"><UploadCloud size={30}/><strong>Choose a dataset</strong><span>CSV · XLSX · XLSM · Maximum 20 MB</span><input type="file" accept=".csv,.xlsx,.xlsm" disabled={busy} onChange={e => void upload(e.target.files?.[0])}/></label>
          <div className="status-line"><Activity size={15}/>{busy ? "PROCESSING" : "READY"} <span>{message}</span></div>
          {profile && <><div className="dataset-title"><div><small>ACTIVE WORKSPACE</small><strong>{dataset?.filename}</strong></div><span className="status-chip">PROFILED</span></div>
            <div className="dataset-stats"><MiniStat label="ROWS" value={profile.rows.toLocaleString()}/><MiniStat label="COLUMNS" value={profile.columns}/><MiniStat label="DUPLICATES" value={profile.duplicate_rows}/><MiniStat label="MEMORY" value={`${(profile.memory_bytes/1024).toFixed(1)} KB`}/></div>
            <div className="actions"><button disabled={busy} onClick={() => void runAction("clean")}>Clean data</button><button className="subtle" disabled={busy} onClick={() => void runAction("database")}>Build SQLite</button><button className="subtle" disabled={busy} onClick={() => void runAction("analytics","GET")}>Analytics</button><a className="button-link" href={`${aiUrl}/legacy/api/workspaces/${dataset?.workspace_id}/download/bundle`} target="_blank" rel="noreferrer">Export ZIP</a></div>
            <div className="schema"><h3>SCHEMA & QUALITY</h3>{profile.fields.slice(0,8).map(field => <div className="schema-row" key={field.name}><strong>{field.name}</strong><span>{field.dtype}</span><span>{field.missing_pct}% missing</span></div>)}</div></>}
          <p className="fineprint">Temporary processing workspace. Do not upload confidential or regulated data. Uploaded scripts and SQL are never executed.</p>
        </section>
        <section className="panel agents">
          <div className="panel-head"><div><span className="step">02 / WORKFORCE</span><h2>Specialist agents</h2></div><Bot/></div>
          <div className="agent-summary"><strong>{registry?.implemented ?? "—"}<small> / {registry?.total ?? "20"}</small></strong><span>capabilities implemented in current MVP</span></div>
          <div className="progress"><i style={{width:`${percent}%`}}/></div>
          <div className="agent-list">{(registry?.agents ?? []).map(agent => <div className="agent-row" key={agent.id}><span className="agent-id">{agent.id}</span><div><strong>{agent.name}</strong><small>{agent.domain}</small></div><span className={`agent-status ${agent.status}`}>{agent.status}</span></div>)}</div>
          <button className="refresh" onClick={() => void loadRegistry()}><RefreshCw size={14}/> Refresh registry</button>
        </section>
      </div>
      <footer><span>CORTEXX AI WORKFORCE</span><span><Server size={13}/> MODULAR SERVICE ARCHITECTURE</span></footer>
    </main>
  </div>;
}
function Metric({icon,label,value,detail}:{icon:ReactNode;label:string;value:string;detail:string}) { return <div className="metric"><div className="metric-icon">{icon}</div><small>{label}</small><strong>{value}</strong><span>{detail}</span></div>; }
function MiniStat({label,value}:{label:string;value:string|number}) { return <div><small>{label}</small><strong>{value}</strong></div>; }
