from __future__ import annotations
import base64, hashlib, hmac, os, sqlite3, tempfile, time, uuid
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from starlette.middleware.base import BaseHTTPMiddleware

from cortexx_core.data import clean_dataframe, descriptive_analytics, profile_dataframe, read_table, safe_filename
from cortexx_core.reports import build_quality_bundle
from cortexx_core.sqlite_store import create_sqlite_database
from cortexx_core.workspaces import load_active_dataframe, load_source_dataframe, workspace_directory

APP_VERSION = "0.2.0"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
WORKDIR = Path(tempfile.gettempdir()) / "cortexx-workforce"
WORKDIR.mkdir(parents=True, exist_ok=True)
class PreviewAuthMiddleware(BaseHTTPMiddleware):
    """Require HTTP Basic auth for the public demo; keep the health probe public."""

    async def dispatch(self, request: Request, call_next):
        if request.url.path == "/health":
            return await call_next(request)

        expected_user = os.getenv("PREVIEW_USERNAME", "")
        expected_password = os.getenv("PREVIEW_PASSWORD", "")
        if not expected_user or not expected_password:
            return JSONResponse(status_code=503, content={"detail": "Preview access is not configured"})

        authorization = request.headers.get("authorization", "")
        try:
            scheme, encoded = authorization.split(" ", 1)
            if scheme.lower() != "basic":
                raise ValueError("Unsupported authentication scheme")
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
            supplied_user, supplied_password = decoded.split(":", 1)
        except (ValueError, UnicodeDecodeError):
            supplied_user, supplied_password = "", ""

        valid_user = hmac.compare_digest(supplied_user, expected_user)
        valid_password = hmac.compare_digest(supplied_password, expected_password)
        if not (valid_user and valid_password):
            return JSONResponse(
                status_code=401,
                content={"detail": "Authentication required"},
                headers={"WWW-Authenticate": 'Basic realm="TIMELORE Preview"'},
            )
        return await call_next(request)


app = FastAPI(title="TIMELORE AI SYSTEM", version=APP_VERSION, description="Local-first data operations and AI workspace preview")
app.add_middleware(PreviewAuthMiddleware)
SESSIONS: dict[str, dict[str, Any]] = {}

AGENTS = [
{"id":"A01","name":"Document Intake","domain":"documents","status":"planned"},
{"id":"A02","name":"OCR & Text Extraction","domain":"documents","status":"planned"},
{"id":"A03","name":"Spreadsheet Analyst","domain":"data","status":"implemented"},
{"id":"A04","name":"Data Profiler","domain":"data","status":"implemented"},
{"id":"A05","name":"Data Cleaner","domain":"data","status":"implemented"},
{"id":"A06","name":"Schema Designer","domain":"database","status":"implemented"},
{"id":"A07","name":"SQLite Data Engineer","domain":"database","status":"implemented"},
{"id":"A08","name":"PostgreSQL Connector","domain":"database","status":"planned"},
{"id":"A09","name":"MySQL Connector","domain":"database","status":"planned"},
{"id":"A10","name":"ETL Orchestrator","domain":"pipelines","status":"planned"},
{"id":"A11","name":"API Data Extractor","domain":"integration","status":"planned"},
{"id":"A12","name":"Quality Assurance","domain":"quality","status":"implemented"},
{"id":"A13","name":"Descriptive Analytics","domain":"analytics","status":"implemented"},
{"id":"A14","name":"Visualization Analyst","domain":"analytics","status":"planned"},
{"id":"A15","name":"BI Report Builder","domain":"reporting","status":"planned"},
{"id":"A16","name":"PDF Report Generator","domain":"reporting","status":"planned"},
{"id":"A17","name":"Presentation Builder","domain":"reporting","status":"planned"},
{"id":"A18","name":"Workflow Automator","domain":"automation","status":"planned"},
{"id":"A19","name":"Provenance & Audit","domain":"governance","status":"implemented"},
{"id":"A20","name":"Delivery Packager","domain":"delivery","status":"implemented"}]

def get_dir(sid: str) -> Path:
    return workspace_directory(WORKDIR, sid, SESSIONS)


def safe_name(name: str) -> str:
    return safe_filename(name)


def profile(df: pd.DataFrame) -> dict[str, Any]:
    return profile_dataframe(df)


def load_df(sid: str) -> pd.DataFrame:
    return load_source_dataframe(WORKDIR, sid, SESSIONS)


@app.get("/health")
def health(): return {"status":"ok","version":APP_VERSION,"storage":"ephemeral"}

@app.get("/api/agents")
def agents(): return {"total":len(AGENTS),"implemented":sum(x["status"]=="implemented" for x in AGENTS),"agents":AGENTS}

@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    filename = safe_name(file.filename or "dataset.csv")
    if Path(filename).suffix.lower() not in (".csv",".xlsx",".xlsm"):
        raise HTTPException(415,"Only CSV, XLSX and XLSM files are accepted")
    raw = await file.read(MAX_UPLOAD_BYTES+1)
    if len(raw)>MAX_UPLOAD_BYTES: raise HTTPException(413,"Upload exceeds 20 MB")
    df = read_table(raw,filename)
    if len(df.columns)==0: raise HTTPException(400,"No columns found")
    sid = uuid.uuid4().hex
    d = WORKDIR/sid
    d.mkdir(parents=True,exist_ok=True)
    df.to_csv(d/"source.csv",index=False)
    digest = hashlib.sha256(raw).hexdigest()
    SESSIONS[sid]={"filename":filename,"sha256":digest,"created":time.time()}
    preview = df.head(100).astype(object).where(pd.notna(df.head(100)),None).to_dict(orient="records")
    return {"workspace_id":sid,"filename":filename,"sha256":digest,"profile":profile(df),"preview":preview}

@app.get("/api/workspaces/{sid}")
def workspace(sid: str):
    df=load_df(sid); m=SESSIONS[sid]
    return {"workspace_id":sid,"filename":m["filename"],"sha256":m["sha256"],"profile":profile(df),
            "preview":df.head(100).astype(object).where(pd.notna(df.head(100)),None).to_dict(orient="records")}

@app.post("/api/workspaces/{sid}/clean")
def clean(sid: str):
    df = load_df(sid)
    before = profile(df)
    cleaned, actions = clean_dataframe(df)
    cleaned.to_csv(get_dir(sid) / "cleaned.csv", index=False)
    return {"before": before, "after": profile(cleaned), "actions": actions}


@app.post("/api/workspaces/{sid}/database")
def database(sid: str):
    directory = get_dir(sid)
    dataframe = load_active_dataframe(WORKDIR, sid, SESSIONS)
    return create_sqlite_database(directory, dataframe)


@app.get("/api/workspaces/{sid}/analytics")
def analytics(sid: str):
    df = load_active_dataframe(WORKDIR, sid, SESSIONS)
    return descriptive_analytics(df)


@app.get("/api/workspaces/{sid}/download/{kind}")
def download(sid: str,kind: str):
    d=get_dir(sid)
    if kind=="cleaned":
        p=d/"cleaned.csv"
        if not p.exists(): raise HTTPException(409,"Run cleaning first")
        return StreamingResponse(open(p,"rb"),media_type="text/csv",headers={"Content-Disposition":'attachment; filename="cleaned_dataset.csv"'})
    if kind=="database":
        p=d/"workspace.sqlite"
        if not p.exists(): raise HTTPException(409,"Create SQLite database first")
        return StreamingResponse(open(p,"rb"),media_type="application/vnd.sqlite3",headers={"Content-Disposition":'attachment; filename="workspace.sqlite"'})
    if kind=="bundle":
        dataframe = load_active_dataframe(WORKDIR, sid, SESSIONS)
        bundle = build_quality_bundle(d, sid, SESSIONS[sid], dataframe)
        return StreamingResponse(
            bundle,
            media_type="application/zip",
            headers={"Content-Disposition":'attachment; filename="cortexx-deliverables.zip"'},
        )
    raise HTTPException(404,"Unknown download type")

@app.get("/",response_class=HTMLResponse)
def home(): return HTMLResponse(PAGE)

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TIMELORE AI SYSTEM</title>
<style>
:root{color-scheme:dark;--bg:#080d18;--panel:#111a2b;--line:#263650;--muted:#91a2bd;--text:#edf3ff;--accent:#63a6ff;--good:#51d6a0}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 80% 0%,#152b4b 0,transparent 42%),var(--bg);color:var(--text);font:15px Inter,system-ui,sans-serif}
header{padding:25px 5%;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:16px}.brand{font-weight:800;letter-spacing:.12em}.brand span{color:var(--accent)}.tag,.muted{color:var(--muted);font-size:12px}
main{max-width:1240px;margin:auto;padding:34px 22px}.hero{margin-bottom:26px}.hero h1{font-size:clamp(30px,5vw,52px);line-height:1.05;margin:8px 0}.hero p{color:var(--muted);max-width:700px;line-height:1.6}
.grid{display:grid;grid-template-columns:repeat(12,1fr);gap:16px}.panel{background:linear-gradient(145deg,#142139,#0e1727);border:1px solid var(--line);border-radius:16px;padding:20px}.upload{grid-column:span 7}.agents{grid-column:span 5}.results{grid-column:span 12;display:none}h2{font-size:17px;margin:0 0 14px}
.drop{border:1px dashed #5275a2;border-radius:12px;padding:26px;text-align:center;background:#0a1424}button{background:var(--accent);border:0;border-radius:9px;color:#061326;font-weight:700;padding:11px 15px;cursor:pointer}button:disabled{opacity:.5}.secondary{background:#263b58;color:var(--text)}.actions{display:flex;gap:9px;flex-wrap:wrap;margin:16px 0}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:9px;margin:15px 0}.stat,.field{padding:12px;background:#0a1424;border:1px solid var(--line);border-radius:9px}.stat b{display:block;font-size:23px}.stat small{color:var(--muted)}
.fieldlist{display:grid;grid-template-columns:repeat(2,1fr);gap:7px}.field{font-size:12px}.pill{display:inline-block;border-radius:99px;padding:3px 8px;background:#153c35;color:var(--good);font-size:10px}.planned{background:#30374a;color:#c0cbe0}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:9px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}th{color:#a9c5ea}.tablewrap{overflow:auto;max-height:340px}.notice{color:var(--muted);font-size:12px;line-height:1.5;margin-top:16px}.status{margin-top:12px;color:var(--good);min-height:20px}.error{color:#ff9e9e}
@media(max-width:800px){.upload,.agents{grid-column:span 12}.stats{grid-template-columns:repeat(2,1fr)}header{flex-direction:column}.fieldlist{grid-template-columns:1fr}}
</style></head><body><header><div><div class="brand">TIMELORE<span> / </span>AI WORKFORCE</div><div class="tag">DATA OPERATIONS PLATFORM · MVP 0.1.0</div></div><div class="tag">DETERMINISTIC CORE · NO PAID API REQUIRED</div></header>
<main><section class="hero"><div class="tag">WORKSPACE / OVERVIEW</div><h1>Turn raw data into<br>usable intelligence.</h1><p>Upload a spreadsheet, inspect data quality, apply transparent cleaning rules, load a local SQLite database and export an auditable deliverables bundle.</p></section>
<div class="grid"><section class="panel upload"><h2>01 / Data intake</h2><div class="drop"><div style="font-size:28px">⇧</div><b>Upload a dataset</b><p class="muted">CSV · XLSX · XLSM · Maximum 20 MB</p><input id="file" type="file" accept=".csv,.xlsx,.xlsm"><br><button id="upload" onclick="uploadFile()">Analyze dataset</button></div><div id="status" class="status"></div><div class="notice">Temporary processing workspace. Do not upload confidential or regulated data. Scripts and SQL are never executed.</div></section>
<section class="panel agents"><h2>02 / Specialist agents</h2><div class="stats"><div class="stat"><b id="total">20</b><small>Catalogued</small></div><div class="stat"><b id="implemented">—</b><small>Implemented</small></div><div class="stat"><b>₹0</b><small>Required API spend</small></div><div class="stat"><b>SQLite</b><small>Local engine</small></div></div><div id="agentlist" class="fieldlist"></div><div class="notice">Implemented capabilities are distinguished from planned specialists. Planned agents are not presented as completed.</div></section>
<section id="results" class="panel results"><h2>03 / Dataset intelligence</h2><div id="stats" class="stats"></div><h2>Schema & quality profile</h2><div class="tablewrap"><table><thead><tr><th>Field</th><th>Type</th><th>Missing</th><th>Unique</th><th>Examples</th></tr></thead><tbody id="fields"></tbody></table></div>
<div class="actions"><button onclick="runClean()">Run deterministic cleaning</button><button class="secondary" onclick="createDb()">Build SQLite database</button><button class="secondary" onclick="getAnalytics()">Refresh analytics</button><button class="secondary" onclick="downloadFile('cleaned')">Clean CSV</button><button class="secondary" onclick="downloadFile('database')">SQLite DB</button><button class="secondary" onclick="downloadFile('bundle')">Export deliverables ZIP</button></div><div id="cleanmsg" class="status"></div><div id="analytics" style="margin-top:18px"></div><h2 style="margin-top:20px">Preview (first 100 rows)</h2><div class="tablewrap"><table><thead id="previewhead"></thead><tbody id="previewbody"></tbody></table></div></section></div></main>
<script>
let sid=null;
async function api(url,opts){const r=await fetch(url,opts||{});let d;try{d=await r.json()}catch(e){d=null}if(!r.ok)throw Error((d&&d.detail)||r.statusText);return d}
function esc(x){return String(x==null?'':x).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
function status(t,bad){let e=document.getElementById('status');e.textContent=t;e.className='status'+(bad?' error':'')}
async function loadAgents(){let d=await api('/api/agents');document.getElementById('total').textContent=d.total;document.getElementById('implemented').textContent=d.implemented;document.getElementById('agentlist').innerHTML=d.agents.map(function(a){return '<div class="field"><b>'+a.id+' · '+esc(a.name)+'</b><br><span class="pill '+(a.status==='planned'?'planned':'')+'">'+a.status+'</span></div>'}).join('')}
async function uploadFile(){let f=document.getElementById('file').files[0];if(!f){status('Select a CSV or Excel file first.',true);return}let b=document.getElementById('upload');b.disabled=true;status('Uploading and profiling…');try{let form=new FormData();form.append('file',f);let d=await api('/api/upload',{method:'POST',body:form});sid=d.workspace_id;showData(d);status('Profile complete. Workspace: '+sid)}catch(e){status(e.message,true)}finally{b.disabled=false}}
function showData(d){document.getElementById('results').style.display='block';let p=d.profile;document.getElementById('stats').innerHTML=[['Rows',p.rows],['Columns',p.columns],['Duplicate rows',p.duplicate_rows],['Memory',Math.round(p.memory_bytes/1024)+' KB']].map(function(x){return '<div class="stat"><b>'+x[1]+'</b><small>'+x[0]+'</small></div>'}).join('');document.getElementById('fields').innerHTML=p.fields.map(function(c){return '<tr><td>'+esc(c.name)+'</td><td>'+esc(c.dtype)+'</td><td>'+c.missing+' ('+c.missing_pct+'%)</td><td>'+c.unique+'</td><td>'+esc((c.examples||[]).join(', '))+'</td></tr>'}).join('');let rows=d.preview||[],cols=Object.keys(rows[0]||{});document.getElementById('previewhead').innerHTML='<tr>'+cols.map(function(c){return '<th>'+esc(c)+'</th>'}).join('')+'</tr>';document.getElementById('previewbody').innerHTML=rows.map(function(r){return '<tr>'+cols.map(function(c){return '<td>'+esc(r[c])+'</td>'}).join('')+'</tr>'}).join('')}
async function runClean(){try{let d=await api('/api/workspaces/'+sid+'/clean',{method:'POST'});document.getElementById('cleanmsg').textContent='Cleaning done. Rows '+d.before.rows+' → '+d.after.rows+'. '+d.actions.join(' · ');await getAnalytics()}catch(e){document.getElementById('cleanmsg').textContent=e.message}}
async function createDb(){try{let d=await api('/api/workspaces/'+sid+'/database',{method:'POST'});document.getElementById('cleanmsg').textContent='SQLite created: '+d.rows_loaded+' rows in '+d.table+'.'}catch(e){document.getElementById('cleanmsg').textContent=e.message}}
async function getAnalytics(){try{let d=await api('/api/workspaces/'+sid+'/analytics'),n=d.numeric_summary,html='<h2>Descriptive analytics</h2>';if(Object.keys(n).length){html+='<div class="tablewrap"><table><tr><th>Field</th><th>Count</th><th>Mean</th><th>Median</th><th>Min</th><th>Max</th></tr>';Object.keys(n).forEach(function(k){let v=n[k];html+='<tr><td>'+esc(k)+'</td><td>'+v.count+'</td><td>'+v.mean+'</td><td>'+v.median+'</td><td>'+v.min+'</td><td>'+v.max+'</td></tr>'});html+='</table></div>'}else html+='<p class="muted">No numeric columns detected.</p>';document.getElementById('analytics').innerHTML=html}catch(e){document.getElementById('analytics').textContent=e.message}}
function downloadFile(kind){if(sid)window.location.href='/api/workspaces/'+sid+'/download/'+kind}
loadAgents().catch(function(e){status(e.message,true)});
</script></body></html>"""
