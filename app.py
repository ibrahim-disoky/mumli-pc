# -*- coding: utf-8 -*-
"""مُملي للكمبيوتر — تفريغ صوتي على الجهاز بلا إنترنت.

نافذة بسيطة: تُسقط فيها ملفات صوتية أو مجلدًا، فيخرج نص عربي/إنجليزي
في ملف .txt و.docx. كل شيء يعمل محليًا: لا حساب ولا إنترنت بعد التنزيل الأول.

تشغيل بلا واجهة (للتجربة أو الأتمتة):
    python app.py --cli "ملف.mp3" --model turbo --lang ar --out النتائج
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
MODELS_DIR = os.path.join(APP_DIR, "models")

DEFAULT_CONFIG = {
    "model": "turbo",
    "language": "ar",
    "txt": True,
    "docx": True,
    "timestamps": False,
    "split_minutes": 0,
    "prompt": "",
    "out_mode": "beside",
    "out_dir": "",
    "threads": 0,
    "docx_font": "Adwaa",
    "docx_size": 14,
    "offline": False,
}


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f) or {})
    except Exception:
        pass
    return cfg


def save_config(cfg: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ------------------------------------------------------------------ CLI
def run_cli(args) -> int:
    from transcriber import Engine, EngineError, collect_audio, human_time
    from writer import write_outputs

    cfg = load_config()
    if args.model:
        cfg["model"] = args.model
    if args.lang:
        cfg["language"] = args.lang
    if args.timestamps:
        cfg["timestamps"] = True
    if args.split:
        cfg["split_minutes"] = args.split
    if args.no_docx:
        cfg["docx"] = False
    if args.no_txt:
        cfg["txt"] = False
    if args.prompt:
        cfg["prompt"] = args.prompt

    files = collect_audio(args.inputs)
    if not files:
        print("لا توجد ملفات صوتية.", file=sys.stderr)
        return 2

    try:
        engine = Engine(cfg["model"], MODELS_DIR, cfg["threads"] or None, cfg["offline"])
        engine.load()
    except EngineError as exc:
        print("خطأ: %s" % exc, file=sys.stderr)
        return 1

    rc = 0
    for path in files:
        print("\n=== %s" % os.path.basename(path))
        try:
            t0 = time.time()
            info = {}
            segs = []
            for item in engine.transcribe(path, cfg["language"], cfg["prompt"]):
                if isinstance(item, dict):
                    info = item
                    print("المدة %s — اللغة %s" % (human_time(item["duration"]), item["language"]))
                else:
                    segs.append(item)
                    print("  [%s] %s" % (human_time(item[0]), item[2]))
            elapsed = time.time() - t0
            out_dir = args.out or (os.path.dirname(path) if cfg["out_mode"] == "beside" else cfg["out_dir"])
            stem = os.path.splitext(os.path.basename(path))[0]
            made = write_outputs(out_dir, stem, segs, cfg,
                                 duration=info.get("duration", 0.0),
                                 detected_lang=info.get("language", ""),
                                 source_name=os.path.basename(path))
            speed = info.get("duration", 0) / elapsed if elapsed else 0
            print("تم في %.0f ثانية (×%.1f من مدة التسجيل)." % (elapsed, speed))
            for k, v in made.items():
                print("%s: %s" % (k, v))
        except EngineError as exc:
            print("خطأ: %s" % exc, file=sys.stderr)
            rc = 1
        except Exception:
            traceback.print_exc()
            rc = 1
    return rc


# ------------------------------------------------------------------ GUI
def build_gui(cfg: dict, initial_paths=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    from transcriber import MODELS, Engine, EngineError, collect_audio, human_time
    from writer import write_outputs

    try:
        from tkinterdnd2 import DND_FILES, TkinterDnD
        root = TkinterDnD.Tk()
        dnd = True
    except Exception:
        root = tk.Tk()
        dnd = False

    root.title("مُملي — تفريغ صوتي على الجهاز")
    root.geometry("820x640")
    root.minsize(720, 560)
    try:
        root.tk.call("tk", "scaling", 1.2)
    except Exception:
        pass

    AR_FONT = ("Segoe UI", 11)
    try:
        import tkinter.font as tkfont
        for fam in ("Segoe UI", "Tahoma", "Arial"):
            if fam in tkfont.families():
                AR_FONT = (fam, 11)
                break
    except Exception:
        pass

    style = ttk.Style()
    try:
        style.theme_use("vista")
    except Exception:
        pass

    files: list[str] = []
    rows: dict[str, str] = {}      # path -> tree iid
    state = {"running": False, "cancel": threading.Event(), "engine": None,
             "engine_key": None, "out_dir": ""}
    q: queue.Queue = queue.Queue()

    # ---------------- top: drop zone ----------------
    top = ttk.Frame(root, padding=(12, 12, 12, 6))
    top.pack(fill="x")

    drop = tk.Frame(top, bg="#f4f6fa", highlightbackground="#9aa7bd",
                    highlightthickness=2, bd=0, height=120)
    drop.pack(fill="x")
    drop.pack_propagate(False)
    lbl_drop = tk.Label(drop, text="اسحب ملفات صوتية أو مجلدًا وأفلته هنا",
                        bg="#f4f6fa", fg="#31405c", font=(AR_FONT[0], 13, "bold"))
    lbl_drop.pack(pady=(26, 4))
    lbl_hint = tk.Label(drop, text="mp3 · wav · m4a · ogg · flac · mp4",
                        bg="#f4f6fa", fg="#6b7a90", font=(AR_FONT[0], 9))
    lbl_hint.pack()

    btns = ttk.Frame(top)
    btns.pack(fill="x", pady=(8, 0))
    b_add = ttk.Button(btns, text="اختيار ملفات")
    b_add.pack(side="right")
    b_folder = ttk.Button(btns, text="اختيار مجلد")
    b_folder.pack(side="right", padx=(0, 6))
    b_clear = ttk.Button(btns, text="تفريغ القائمة")
    b_clear.pack(side="left")

    # ---------------- middle: list ----------------
    mid = ttk.Frame(root, padding=(12, 0, 12, 6))
    mid.pack(fill="both", expand=True)

    cols = ("file", "state", "time")
    tree = ttk.Treeview(mid, columns=cols, show="headings", height=9)
    tree.heading("file", text="الملف")
    tree.heading("state", text="الحالة")
    tree.heading("time", text="المدة")
    tree.column("file", width=470, anchor="e")
    tree.column("state", width=180, anchor="center")
    tree.column("time", width=90, anchor="center")
    tree.pack(side="right", fill="both", expand=True)
    sb = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
    sb.pack(side="right", fill="y")
    tree.configure(yscrollcommand=sb.set)

    # ---------------- options ----------------
    opt = ttk.LabelFrame(root, text="الإعدادات", padding=(10, 8))
    opt.pack(fill="x", padx=12, pady=(0, 6))

    row1 = ttk.Frame(opt)
    row1.pack(fill="x")

    ttk.Label(row1, text="اللغة:").pack(side="right")
    lang_var = tk.StringVar(value=cfg["language"])
    lang_box = ttk.Combobox(row1, textvariable=lang_var, width=10, state="readonly",
                            values=("ar", "en", "auto"))
    lang_box.pack(side="right", padx=(4, 14))

    ttk.Label(row1, text="النموذج:").pack(side="right")
    model_labels = ["%s — %s" % (MODELS[k]["label"], k) for k in ("turbo", "medium", "small")]
    model_var = tk.StringVar(value=next(
        (m for m in model_labels if m.endswith(cfg["model"])), model_labels[0]))
    model_box = ttk.Combobox(row1, textvariable=model_var, width=26, state="readonly",
                             values=model_labels)
    model_box.pack(side="right", padx=(4, 14))

    ts_var = tk.BooleanVar(value=bool(cfg["timestamps"]))
    ttk.Checkbutton(row1, text="طوابع زمنية", variable=ts_var).pack(side="right", padx=(0, 12))
    txt_var = tk.BooleanVar(value=bool(cfg["txt"]))
    ttk.Checkbutton(row1, text="txt", variable=txt_var).pack(side="right", padx=(0, 8))
    docx_var = tk.BooleanVar(value=bool(cfg["docx"]))
    ttk.Checkbutton(row1, text="docx", variable=docx_var).pack(side="right", padx=(0, 8))

    row2 = ttk.Frame(opt)
    row2.pack(fill="x", pady=(8, 0))
    ttk.Label(row2, text="تقسيم الملفات الطويلة كل (دقيقة، 0 = بلا تقسيم):").pack(side="right")
    split_var = tk.StringVar(value=str(cfg["split_minutes"]))
    ttk.Spinbox(row2, from_=0, to=120, increment=5, width=5,
                textvariable=split_var).pack(side="right", padx=(4, 14))
    ttk.Label(row2, text="أسماء/مصطلحات متوقعة (اختياري):").pack(side="right")
    prompt_var = tk.StringVar(value=cfg["prompt"])
    ttk.Entry(row2, textvariable=prompt_var, width=32).pack(side="right", padx=(4, 0), fill="x", expand=True)

    row3 = ttk.Frame(opt)
    row3.pack(fill="x", pady=(8, 0))
    out_mode_var = tk.StringVar(value=cfg["out_mode"])
    ttk.Radiobutton(row3, text="بجانب الملف الأصلي", value="beside",
                    variable=out_mode_var).pack(side="right", padx=(0, 10))
    ttk.Radiobutton(row3, text="في مجلد:", value="custom",
                    variable=out_mode_var).pack(side="right")
    out_dir_var = tk.StringVar(value=cfg["out_dir"])
    out_entry = ttk.Entry(row3, textvariable=out_dir_var, width=30)
    out_entry.pack(side="right", padx=(6, 6))
    b_pick = ttk.Button(row3, text="…", width=3)
    b_pick.pack(side="right")

    # ---------------- bottom: run + progress ----------------
    bot = ttk.Frame(root, padding=(12, 0, 12, 10))
    bot.pack(fill="x")
    run_btn = ttk.Button(bot, text="ابدأ التفريغ")
    run_btn.pack(side="right")
    stop_btn = ttk.Button(bot, text="إيقاف", state="disabled")
    stop_btn.pack(side="right", padx=(0, 6))
    open_btn = ttk.Button(bot, text="فتح مجلد النتائج", state="disabled")
    open_btn.pack(side="left")

    prog = ttk.Progressbar(bot, mode="determinate", maximum=100)
    prog.pack(fill="x", pady=(8, 4))
    status = ttk.Label(bot, text="جاهز.", anchor="e")
    status.pack(fill="x")

    log_box = tk.Text(root, height=4, wrap="word", font=(AR_FONT[0], 9),
                      bg="#fbfbfd", fg="#3a4557", relief="flat")
    log_box.pack(fill="x", padx=12, pady=(0, 10))
    log_box.configure(state="disabled")

    def log(msg: str):
        log_box.configure(state="normal")
        log_box.insert("end", msg + "\n")
        log_box.see("end")
        log_box.configure(state="disabled")

    # ---------------- file handling ----------------
    def add_paths(paths):
        got = collect_audio(paths)
        if not got:
            log("لم أجد ملفات صوتية في ما أُسقط.")
            return
        for p in got:
            if p in files:
                continue
            files.append(p)
            iid = tree.insert("", "end", values=(os.path.basename(p), "في الانتظار", ""))
            rows[p] = iid
        status.configure(text="%d ملف في القائمة." % len(files))

    def set_row(path, state_text=None, time_text=None):
        iid = rows.get(path)
        if not iid:
            return
        vals = list(tree.item(iid, "values"))
        if state_text is not None:
            vals[1] = state_text
        if time_text is not None:
            vals[2] = time_text
        tree.item(iid, values=vals)

    def choose_files():
        ps = filedialog.askopenfilenames(title="اختر ملفات صوتية")
        if ps:
            add_paths(list(ps))

    def choose_folder():
        d = filedialog.askdirectory(title="اختر مجلدًا")
        if d:
            add_paths([d])

    def pick_out():
        d = filedialog.askdirectory(title="مجلد النتائج")
        if d:
            out_dir_var.set(d)
            out_mode_var.set("custom")

    def clear_list():
        if state["running"]:
            return
        files.clear()
        rows.clear()
        for iid in tree.get_children():
            tree.delete(iid)
        status.configure(text="القائمة فارغة.")

    b_add.configure(command=choose_files)
    b_folder.configure(command=choose_folder)
    b_clear.configure(command=clear_list)
    b_pick.configure(command=pick_out)

    if dnd:
        def on_drop(event):
            add_paths(root.tk.splitlist(event.data))
        for w in (drop, lbl_drop, lbl_hint, tree):
            try:
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
            except Exception:
                pass
        lbl_hint.configure(text="mp3 · wav · m4a · ogg · flac · mp4   (أو استخدم الأزرار)")
    else:
        lbl_hint.configure(text="mp3 · wav · m4a · ogg · flac · mp4   (استخدم الأزرار)")

    # ---------------- worker ----------------
    def worker(paths, opts):
        try:
            engine = state["engine"]
            if engine is None or state["engine_key"] != opts["model"]:
                q.put(("status", "تحميل النموذج… (أول مرة يستغرق وقتًا)"))
                engine = Engine(opts["model"], MODELS_DIR, opts["threads"] or None, opts["offline"])
                engine.load()
                state["engine"] = engine
                state["engine_key"] = opts["model"]
                q.put(("log", "النموذج جاهز: " + opts["model"]))

            for idx, path in enumerate(paths, 1):
                if state["cancel"].is_set():
                    break
                name = os.path.basename(path)
                q.put(("row", path, "جارٍ التفريغ…"))
                q.put(("status", "(%d/%d) %s" % (idx, len(paths), name)))
                t0 = time.time()
                info = {}
                segs = []
                try:
                    for item in engine.transcribe(path, opts["language"], opts["prompt"],
                                                  cancel=state["cancel"]):
                        if isinstance(item, dict):
                            info = item
                            q.put(("row", path, None, human_time(item["duration"])))
                        else:
                            segs.append(item)
                            dur = info.get("duration") or 0
                            if dur:
                                pct = min(99.0, item[1] / dur * 100.0)
                                q.put(("progress", pct))
                            q.put(("status", "%s — %s" % (name, human_time(item[1]))))
                except EngineError as exc:
                    q.put(("row", path, "خطأ"))
                    q.put(("log", "%s: %s" % (name, exc)))
                    continue

                if state["cancel"].is_set():
                    q.put(("row", path, "متوقف"))
                    break

                out_dir = opts["out_dir"] if opts["out_mode"] == "custom" and opts["out_dir"] \
                    else os.path.dirname(path)
                stem = os.path.splitext(name)[0]
                try:
                    made = write_outputs(out_dir, stem, segs, opts,
                                         duration=info.get("duration", 0.0),
                                         detected_lang=info.get("language", ""),
                                         source_name=name)
                except Exception as exc:
                    q.put(("row", path, "خطأ في الحفظ"))
                    q.put(("log", "تعذّر الحفظ: %s" % exc))
                    continue
                elapsed = time.time() - t0
                speed = (info.get("duration", 0) / elapsed) if elapsed else 0
                q.put(("row", path, "تم (×%.1f)" % speed))
                q.put(("progress", 100.0))
                q.put(("log", "حُفظ: " + " ، ".join(os.path.basename(v) for v in made.values())))
                state["out_dir"] = out_dir
        except EngineError as exc:
            q.put(("log", str(exc)))
            q.put(("status", "توقّف: %s" % exc))
        except Exception:
            q.put(("log", "خطأ غير متوقع:\n" + traceback.format_exc()))
        finally:
            q.put(("done", None))

    def start():
        if state["running"]:
            return
        if not files:
            messagebox.showinfo("مُملي", "أضف ملفات أولًا.")
            return
        try:
            split_min = int(float(split_var.get() or 0))
        except Exception:
            split_min = 0
        opts = {
            "model": model_var.get().split("— ")[-1].strip(),
            "language": lang_var.get(),
            "txt": txt_var.get(),
            "docx": docx_var.get(),
            "timestamps": ts_var.get(),
            "split_minutes": split_min,
            "prompt": prompt_var.get(),
            "out_mode": out_mode_var.get(),
            "out_dir": out_dir_var.get(),
            "threads": cfg.get("threads", 0),
            "offline": cfg.get("offline", False),
            "docx_font": cfg.get("docx_font", "Adwaa"),
            "docx_size": cfg.get("docx_size", 14),
            "rtl": True,
        }
        cfg.update({k: opts[k] for k in ("model", "language", "txt", "docx",
                                          "timestamps", "split_minutes", "prompt",
                                          "out_mode", "out_dir")})
        save_config(cfg)
        state["running"] = True
        state["cancel"].clear()
        run_btn.configure(state="disabled")
        stop_btn.configure(state="normal")
        open_btn.configure(state="disabled")
        prog.configure(value=0)
        for p in files:
            set_row(p, "في الانتظار", tree.item(rows[p], "values")[2])
        threading.Thread(target=worker, args=(list(files), opts), daemon=True).start()

    def stop():
        state["cancel"].set()
        status.configure(text="يُوقف بعد المقطع الحالي…")

    def open_out():
        d = state["out_dir"]
        if not d or not os.path.isdir(d):
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(d)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system('open "%s"' % d)
            else:
                os.system('xdg-open "%s" >/dev/null 2>&1 &' % d)
        except Exception:
            pass

    run_btn.configure(command=start)
    stop_btn.configure(command=stop)
    open_btn.configure(command=open_out)

    def open_selected(_event=None):
        sel = tree.selection()
        if not sel:
            return
        path = next((p for p, i in rows.items() if i == sel[0]), None)
        if not path:
            return
        base = os.path.splitext(path)[0]
        for ext in (".docx", ".txt"):
            cand = base + ext
            if os.path.exists(cand):
                try:
                    if sys.platform.startswith("win"):
                        os.startfile(cand)  # type: ignore[attr-defined]
                    else:
                        os.system('xdg-open "%s" >/dev/null 2>&1 &' % cand)
                except Exception:
                    pass
                return

    tree.bind("<Double-1>", open_selected)

    # ---------------- poll queue ----------------
    def pump():
        try:
            while True:
                item = q.get_nowait()
                kind = item[0]
                if kind == "status":
                    status.configure(text=item[1])
                elif kind == "log":
                    log(item[1])
                elif kind == "row":
                    _, path, st, tm = (list(item) + [None, None])[:4]
                    set_row(path, st, tm)
                elif kind == "progress":
                    prog.configure(value=item[1])
                elif kind == "done":
                    state["running"] = False
                    run_btn.configure(state="normal")
                    stop_btn.configure(state="disabled")
                    open_btn.configure(state="normal")
                    if state["cancel"].is_set():
                        status.configure(text="أُوقف.")
                    else:
                        status.configure(text="انتهى.")
        except queue.Empty:
            pass
        root.after(120, pump)

    root.after(120, pump)
    if initial_paths:
        root.after(300, lambda: add_paths(list(initial_paths)))
    return root


def main(argv=None):
    ap = argparse.ArgumentParser(description="مُملي للكمبيوتر — تفريغ صوتي على الجهاز")
    ap.add_argument("inputs", nargs="*", help="ملفات أو مجلدات")
    ap.add_argument("--cli", action="store_true", help="تشغيل بلا واجهة")
    ap.add_argument("--model", choices=("turbo", "medium", "small"))
    ap.add_argument("--lang", choices=("ar", "en", "auto"))
    ap.add_argument("--out")
    ap.add_argument("--timestamps", action="store_true")
    ap.add_argument("--split", type=int, default=0)
    ap.add_argument("--prompt")
    ap.add_argument("--no-docx", action="store_true")
    ap.add_argument("--no-txt", action="store_true")
    args = ap.parse_args(argv)

    if args.cli:
        if not args.inputs:
            print("حدد ملفات.", file=sys.stderr)
            return 2
        return run_cli(args)

    cfg = load_config()
    root = build_gui(cfg, args.inputs)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
