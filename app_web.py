# -*- coding: utf-8 -*-
"""مُملي للكمبيوتر — نسخة الواجهة داخل المتصفح (محلية بالكامل).

تعمل على 127.0.0.1 فقط، ولا ترسل شيئًا إلى أي جهة خارجية.
تُستخدم بدل نافذة Tk عندما لا تعرض النافذة العربية مضبوطة.

    python app_web.py
"""
from __future__ import annotations

import json
import mimetypes
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(APP_DIR, "models")
OUT_DIR = os.path.join(APP_DIR, "نتائج")
WORK_DIR = os.path.join(tempfile.gettempdir(), "mumli-web-uploads")

sys.path.insert(0, APP_DIR)
from transcriber import MODELS, Engine, EngineError, human_time  # noqa: E402
from writer import write_outputs  # noqa: E402

STATE = {
    "running": False,
    "cancel": threading.Event(),
    "files": {},          # id -> dict
    "order": [],          # ids
    "engine": None,
    "engine_key": None,
    "log": [],
}
LOCK = threading.Lock()


def add_log(msg: str):
    with LOCK:
        STATE["log"].append("%s %s" % (time.strftime("%H:%M:%S"), msg))
        STATE["log"] = STATE["log"][-200:]


PAGE = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>مُملي — تفريغ صوتي على الجهاز</title>
<style>
  :root{
    --bg:#0f172a; --panel:#16223a; --panel2:#1d2c48; --line:#2b3d5e;
    --text:#e8eef8; --muted:#9fb0c9; --accent:#3b82f6; --ok:#22c55e; --warn:#f59e0b; --err:#ef4444;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:"Segoe UI","Tahoma","Noto Sans Arabic",system-ui,sans-serif;font-size:16px}
  .wrap{max-width:980px;margin:0 auto;padding:24px 20px 60px}
  h1{font-size:26px;margin:0 0 4px}
  .sub{color:var(--muted);font-size:14px;margin-bottom:20px}
  #drop{border:2px dashed var(--line);border-radius:16px;background:var(--panel);
        padding:34px 20px;text-align:center;transition:.15s;cursor:pointer}
  #drop.hot{border-color:var(--accent);background:#1b2a47}
  #drop .big{font-size:19px;font-weight:600;margin-bottom:6px}
  #drop .small{color:var(--muted);font-size:13px}
  .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-top:14px}
  button{background:var(--accent);color:#fff;border:0;border-radius:10px;padding:10px 18px;
         font-size:15px;font-family:inherit;cursor:pointer}
  button.ghost{background:var(--panel2);color:var(--text);border:1px solid var(--line)}
  button:disabled{opacity:.45;cursor:default}
  .card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;margin-top:18px}
  .card h2{font-size:15px;margin:0 0 12px;color:var(--muted);font-weight:600}
  label{font-size:14px;color:var(--muted);margin-inline-end:6px}
  select,input[type=text],input[type=number]{
    background:var(--panel2);color:var(--text);border:1px solid var(--line);
    border-radius:8px;padding:8px 10px;font-family:inherit;font-size:14px}
  input[type=text]{min-width:260px}
  ul{list-style:none;margin:0;padding:0}
  li{display:flex;gap:12px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line)}
  li:last-child{border-bottom:0}
  .name{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .st{font-size:13px;color:var(--muted);min-width:120px;text-align:left}
  .bar{height:6px;background:var(--panel2);border-radius:4px;overflow:hidden;width:120px}
  .bar>i{display:block;height:100%;width:0;background:var(--accent);transition:width .3s}
  a.dl{color:#7dd3fc;text-decoration:none;font-size:13px;margin-inline-start:8px}
  pre{white-space:pre-wrap;color:var(--muted);font-size:13px;margin:0;max-height:170px;overflow:auto;
      font-family:inherit;direction:rtl}
  .hint{color:var(--muted);font-size:13px;margin-top:8px}
  .ok{color:var(--ok)} .err{color:var(--err)}
</style>
</head>
<body>
<div class="wrap">
  <h1>مُملي — تفريغ صوتي على الجهاز</h1>
  <div class="sub">لا حساب، ولا رفع للسحابة، ولا إنترنت. كل التفريغ يحدث في هذا الجهاز.</div>

  <div id="drop">
    <div class="big">اسحب ملفات صوتية أو مجلدًا وأفلته هنا</div>
    <div class="small">mp3 · wav · m4a · ogg · flac · mp4 — أو اضغط لاختيار الملفات</div>
  </div>
  <div class="row">
    <button class="ghost" id="pickFiles">اختيار ملفات</button>
    <button class="ghost" id="pickFolder">اختيار مجلد</button>
    <button class="ghost" id="clearBtn">تفريغ القائمة</button>
    <input type="file" id="fileInput" multiple accept="audio/*,video/*" hidden>
    <input type="file" id="dirInput" webkitdirectory directory multiple hidden>
  </div>

  <div class="card">
    <h2>الإعدادات</h2>
    <div class="row">
      <label>اللغة</label>
      <select id="lang"><option value="ar" selected>عربي</option><option value="en">إنجليزي</option><option value="auto">تلقائي</option></select>
      <label>النموذج</label>
      <select id="model">
        <option value="turbo" selected>دقيق (موصى به)</option>
        <option value="medium">متوازن</option>
        <option value="small">سريع (أقل دقة)</option>
      </select>
      <label><input type="checkbox" id="ts"> طوابع زمنية</label>
      <label>تقسيم كل (دقيقة)</label>
      <input type="number" id="split" value="0" min="0" max="120" style="width:80px">
    </div>
    <div class="row">
      <label>أسماء ومصطلحات متوقعة (اختياري)</label>
      <input type="text" id="prompt" placeholder="مثال: مصعب بن عمير، عمدة الحفاظ، ابن فارس">
    </div>
    <div class="hint">النتائج تُكتب في مجلد «نتائج» بجانب البرنامج، ويمكن تنزيلها من القائمة.</div>
  </div>

  <div class="row">
    <button id="startBtn">ابدأ التفريغ</button>
    <button class="ghost" id="stopBtn" disabled>إيقاف</button>
  </div>

  <div class="card">
    <h2>الملفات</h2>
    <ul id="list"><li class="hint">لم تُضف ملفات بعد.</li></ul>
  </div>

  <div class="card">
    <h2>سجل</h2>
    <pre id="log"></pre>
  </div>
</div>

<script>
const $ = s => document.querySelector(s);
let items = [];   // {id,name,state,progress,txt,docx,size}

function render(){
  const list = $("#list");
  if(!items.length){ list.innerHTML = '<li class="hint">لم تُضف ملفات بعد.</li>'; return; }
  list.innerHTML = items.map(it => {
    const pct = Math.round((it.progress||0));
    const links = (it.txt||it.docx)
      ? `<span>${it.txt?`<a class="dl" href="/api/file?id=${it.id}&fmt=txt">txt</a>`:""}${it.docx?`<a class="dl" href="/api/file?id=${it.id}&fmt=docx">docx</a>`:""}</span>` : "";
    return `<li><span class="name" title="${it.name}">${it.name}</span>
      <span class="st">${it.state||"في الانتظار"}</span>
      <span class="bar"><i style="width:${pct}%"></i></span>
      ${links}</li>`;
  }).join("");
}

async function upload(files){
  for(const f of files){
    const rel = f.webkitRelativePath || f.name;
    const r = await fetch("/api/upload?name=" + encodeURIComponent(rel), {method:"POST", body:f});
    const j = await r.json();
    items.push({id:j.id, name:rel, state:"في الانتظار", progress:0});
    render();
  }
}

$("#drop").addEventListener("click", ()=>$("#fileInput").click());
$("#pickFiles").addEventListener("click", ()=>$("#fileInput").click());
$("#pickFolder").addEventListener("click", ()=>$("#dirInput").click());
$("#fileInput").addEventListener("change", e => upload(e.target.files));
$("#dirInput").addEventListener("change", e => upload(e.target.files));
$("#clearBtn").addEventListener("click", ()=>{ items = []; render(); });

["dragenter","dragover"].forEach(ev=>$("#drop").addEventListener(ev, e=>{
  e.preventDefault(); $("#drop").classList.add("hot");
}));
["dragleave","drop"].forEach(ev=>$("#drop").addEventListener(ev, e=>{
  e.preventDefault(); $("#drop").classList.remove("hot");
}));
$("#drop").addEventListener("drop", async e=>{
  e.preventDefault();
  const dt = e.dataTransfer;
  if(!dt) return;
  const files = [];
  const entries = [...(dt.items||[])].map(i=>i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean);
  if(entries.length){
    const walk = async (entry, path) => {
      if(entry.isFile){
        const f = await new Promise(res=>entry.file(res));
        Object.defineProperty(f, "webkitRelativePath", {value: path + f.name});
        files.push(f);
      } else if(entry.isDirectory){
        const reader = entry.createReader();
        const read = () => new Promise(res=>reader.readEntries(res));
        let batch;
        while((batch = await read()).length){
          for(const e2 of batch) await walk(e2, path + entry.name + "/");
        }
      }
    };
    for(const en of entries) await walk(en, "");
  } else {
    files.push(...dt.files);
  }
  if(files.length) upload(files);
});

$("#startBtn").addEventListener("click", async ()=>{
  if(!items.length) return;
  const body = {
    ids: items.map(i=>i.id),
    lang: $("#lang").value, model: $("#model").value,
    timestamps: $("#ts").checked, split: parseInt($("#split").value||"0",10),
    prompt: $("#prompt").value
  };
  $("#startBtn").disabled = true; $("#stopBtn").disabled = false;
  await fetch("/api/start", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  poll();
});
$("#stopBtn").addEventListener("click", ()=>fetch("/api/stop", {method:"POST"}));

let timer = null;
function poll(){
  clearTimeout(timer);
  fetch("/api/status").then(r=>r.json()).then(s=>{
    if(s.files){
      for(const f of s.files){
        let it = items.find(i=>i.id===f.id);
        if(!it){ it = {id:f.id, name:f.name, progress:0}; items.push(it); }
        Object.assign(it, f);
      }
      render();
    }
    $("#log").textContent = (s.log||[]).join("\n");
    $("#startBtn").disabled = s.running;
    $("#stopBtn").disabled = !s.running;
    timer = setTimeout(poll, 700);
  }).catch(()=>{ timer = setTimeout(poll, 2000); });
}
poll();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "MumliPC/1.0"

    def log_message(self, fmt, *args):  # صامت
        pass

    # ---------- helpers ----------
    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    # ---------- GET ----------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/status":
            with LOCK:
                files = []
                for fid in STATE["order"]:
                    f = STATE["files"].get(fid)
                    if f:
                        files.append({k: f.get(k) for k in
                                      ("id", "name", "state", "progress", "txt", "docx")})
                out = {"running": STATE["running"], "files": files, "log": STATE["log"][-40:]}
            self._json(out)
            return
        if path == "/api/file":
            q = urllib.parse.parse_qs(parsed.query)
            fid = (q.get("id") or [""])[0]
            fmt = (q.get("fmt") or ["txt"])[0]
            with LOCK:
                f = STATE["files"].get(fid) or {}
            target = f.get(fmt)
            if not target or not os.path.isfile(target):
                self._send(404, b"not found")
                return
            data = open(target, "rb").read()
            name = os.path.basename(target)
            ctype = ("application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                     if fmt == "docx" else "text/plain; charset=utf-8")
            self._send(200, data, ctype, {
                "Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(name)})
            return
        self._send(404, b"not found")

    # ---------- POST ----------
    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length") or 0)

        if path == "/api/upload":
            q = urllib.parse.parse_qs(parsed.query)
            name = os.path.basename((q.get("name") or ["audio"])[0].replace("\\", "/")) or "audio"
            fid = uuid.uuid4().hex[:12]
            os.makedirs(WORK_DIR, exist_ok=True)
            dest = os.path.join(WORK_DIR, fid + "_" + name)
            remaining = length
            with open(dest, "wb") as out:
                while remaining > 0:
                    chunk = self.rfile.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    remaining -= len(chunk)
            with LOCK:
                STATE["files"][fid] = {"id": fid, "name": name, "path": dest,
                                       "state": "في الانتظار", "progress": 0}
                STATE["order"].append(fid)
            self._json({"id": fid})
            return

        body = self.rfile.read(length) if length else b"{}"

        if path == "/api/start":
            try:
                opts = json.loads(body or b"{}")
            except Exception:
                opts = {}
            ids = [i for i in opts.get("ids", []) if i in STATE["files"]]
            if not ids:
                self._json({"ok": False, "error": "لا ملفات"}, 400)
                return
            if STATE["running"]:
                self._json({"ok": False, "error": "يعمل بالفعل"}, 409)
                return
            STATE["running"] = True
            STATE["cancel"].clear()
            threading.Thread(target=worker, args=(ids, opts), daemon=True).start()
            self._json({"ok": True})
            return

        if path == "/api/stop":
            STATE["cancel"].set()
            self._json({"ok": True})
            return

        if path == "/api/quit":
            self._json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        self._send(404, b"not found")


def worker(ids, opts):
    lang = opts.get("lang", "ar")
    model_key = opts.get("model", "turbo")
    prompt = opts.get("prompt", "") or ""
    cfg = {
        "txt": True, "docx": True,
        "timestamps": bool(opts.get("timestamps")),
        "split_minutes": int(opts.get("split") or 0),
        "docx_font": "Adwaa", "docx_size": 14, "rtl": True,
    }
    try:
        if STATE["engine"] is None or STATE["engine_key"] != model_key:
            set_state(ids, "تحميل النموذج…")
            add_log("تحميل النموذج: " + model_key)
            eng = Engine(model_key, MODELS_DIR, None, False)
            eng.load()
            STATE["engine"] = eng
            STATE["engine_key"] = model_key
            add_log("النموذج جاهز")

        eng = STATE["engine"]
        for fid in ids:
            if STATE["cancel"].is_set():
                break
            f = STATE["files"][fid]
            f["state"] = "جارٍ التفريغ…"
            f["progress"] = 0
            t0 = time.time()
            info, segs = {}, []
            try:
                for item in eng.transcribe(f["path"], lang, prompt, cancel=STATE["cancel"]):
                    if isinstance(item, dict):
                        info = item
                    else:
                        segs.append(item)
                        dur = info.get("duration") or 0
                        if dur:
                            f["progress"] = min(99, item[1] / dur * 100)
            except EngineError as exc:
                f["state"] = "خطأ"
                add_log("%s: %s" % (f["name"], exc))
                continue
            if STATE["cancel"].is_set():
                f["state"] = "متوقف"
                break
            os.makedirs(OUT_DIR, exist_ok=True)
            stem = os.path.splitext(f["name"])[0]
            try:
                made = write_outputs(OUT_DIR, stem, segs, cfg,
                                     duration=info.get("duration", 0.0),
                                     detected_lang=info.get("language", ""),
                                     source_name=f["name"])
            except Exception as exc:
                f["state"] = "خطأ في الحفظ"
                add_log("تعذّر الحفظ: %s" % exc)
                continue
            f["txt"] = made.get("txt")
            f["docx"] = made.get("docx")
            elapsed = time.time() - t0
            speed = (info.get("duration", 0) / elapsed) if elapsed else 0
            f["progress"] = 100
            f["state"] = "تم (×%.1f)" % speed
            add_log("تم: %s — %s" % (f["name"], human_time(info.get("duration", 0))))
    except EngineError as exc:
        add_log(str(exc))
        set_state(ids, "خطأ")
    except Exception as exc:
        add_log("خطأ غير متوقع: %s" % exc)
        set_state(ids, "خطأ")
    finally:
        STATE["running"] = False


def set_state(ids, text):
    for fid in ids:
        f = STATE["files"].get(fid)
        if f and not f.get("state", "").startswith("تم"):
            f["state"] = text


def main():
    host = "127.0.0.1"
    port = 8765
    for p in range(8765, 8800):
        try:
            httpd = ThreadingHTTPServer((host, p), Handler)
            port = p
            break
        except OSError:
            continue
    else:
        print("لا منفذ متاح", file=sys.stderr)
        return 1
    url = "http://%s:%d/" % (host, port)
    print("مُملي يعمل على: %s" % url)
    print("أغلق هذه النافذة لإنهاء البرنامج.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
