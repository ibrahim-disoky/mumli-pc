# -*- coding: utf-8 -*-
"""محرك التفريغ: faster-whisper على المعالج (CPU) — بلا إنترنت بعد التنزيل الأول.

لا يستخدم أي حساب ولا يرفع شيئًا: كل التفريغ داخل الجهاز.
"""
from __future__ import annotations

import os
import time

# مفاتيح النماذج: المفتاح يُحفظ في الإعدادات، والقيم تُعرض في الواجهة.
MODELS = {
    "turbo": {
        "repo": "Zoont/faster-whisper-large-v3-turbo-int8-ct2",
        "fallbacks": ["deepdml/faster-whisper-large-v3-turbo-ct2"],
        "label": "دقيق (موصى به)",
        "size": "~0.8 جيجا تنزيل",
        "ram": "~2 جيجا ذاكرة",
    },
    "medium": {
        "repo": "Systran/faster-whisper-medium",
        "fallbacks": [],
        "label": "متوازن",
        "size": "~1.5 جيجا تنزيل",
        "ram": "~2.5 جيجا ذاكرة",
    },
    "small": {
        "repo": "Systran/faster-whisper-small",
        "fallbacks": [],
        "label": "سريع (أقل دقة)",
        "size": "~0.5 جيجا تنزيل",
        "ram": "~1.2 جيجا ذاكرة",
    },
}

DEFAULT_MODEL = "turbo"

AUDIO_EXT = {
    ".mp3", ".wav", ".m4a", ".m4b", ".ogg", ".oga", ".opus", ".flac", ".aac",
    ".wma", ".amr", ".aiff", ".aif", ".caf", ".3gp", ".webm", ".mp4", ".m4v",
    ".mov", ".mkv", ".avi", ".wmv",
}


class EngineError(RuntimeError):
    pass


class Engine:
    """يحمّل النموذج مرة واحدة ثم يفرّغ أي عدد من الملفات."""

    def __init__(self, model_key: str = DEFAULT_MODEL, models_dir: str | None = None,
                 threads: int | None = None, offline: bool = False):
        if model_key not in MODELS:
            raise EngineError(f"نموذج غير معروف: {model_key}")
        self.model_key = model_key
        self.repo = MODELS[model_key]["repo"]
        self.models_dir = models_dir
        self.threads = threads or max(1, (os.cpu_count() or 4))
        self.offline = offline
        self._model = None

    # ---------- تحميل النموذج ----------
    def load(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except Exception as exc:  # pragma: no cover
            raise EngineError(
                "مكتبة faster-whisper غير مثبتة. شغّل install.bat أولًا.\n" + str(exc)
            ) from exc

        kwargs = dict(
            device="cpu",
            compute_type="int8",
            cpu_threads=self.threads,
            num_workers=1,
            download_root=self.models_dir,
        )
        repos = [self.repo] + list(MODELS[self.model_key].get("fallbacks") or [])
        last_exc = None
        oom = False
        for repo in repos:
            try:
                self._model = WhisperModel(repo, local_files_only=self.offline, **kwargs)
                return self._model
            except Exception as exc:
                last_exc = exc
                msg = str(exc)
                if isinstance(exc, MemoryError) or "memory" in msg.lower() or "bad_alloc" in msg.lower():
                    oom = True
                    continue
                continue
        exc = last_exc
        msg = str(exc) if exc is not None else ""
        if oom and not msg:
            msg = "memory"
        if oom:
            raise EngineError(
                "الذاكرة لا تكفي لتحميل النموذج «%s». اختر نموذجًا أصغر (سريع) أو أغلق برامج أخرى."
                % self.model_key
            ) from exc
        if self.offline:
            raise EngineError(
                "النموذج غير موجود على الجهاز (وضع بلا إنترنت). شغّل download_model.py مرة واحدة وهو متصل."
            ) from exc
        raise EngineError("تعذّر تحميل النموذج: " + msg) from exc

    # ---------- التفريغ ----------
    def transcribe(self, path: str, language: str = "ar", prompt: str = "",
                   cancel=None, beam_size: int = 5):
        """مولّد يعطي (start, end, text) لكل مقطع، ويعطي معلومات الملف أولًا.

        أول ما يُرجَع هو dict فيه duration و language، ثم tuples.
        """
        model = self.load()
        lang = None if language in ("auto", "", None) else language
        try:
            segments, info = model.transcribe(
                path,
                language=lang,
                beam_size=beam_size,
                vad_filter=True,
                initial_prompt=(prompt.strip() or None),
                condition_on_previous_text=True,    # أثبت في العربية من الفصل بين المقاطع
                without_timestamps=False,
            )
        except Exception as exc:
            msg = str(exc)
            if "memory" in msg.lower():
                raise EngineError("الذاكرة لا تكفي. جرّب نموذجًا أصغر.") from exc
            raise EngineError("تعذّر قراءة الملف الصوتي: " + msg) from exc

        yield {"duration": float(getattr(info, "duration", 0.0) or 0.0),
               "language": getattr(info, "language", "") or ""}

        for seg in segments:
            if cancel is not None and cancel.is_set():
                break
            text = (seg.text or "").strip()
            if text:
                yield (float(seg.start or 0.0), float(seg.end or 0.0), text)


def human_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def estimate_speed(duration: float, elapsed: float) -> str:
    if elapsed <= 0 or duration <= 0:
        return ""
    return "×%.1f" % (duration / elapsed)


def probe_duration(path: str) -> float:
    """مدة تقريبية بلا فك ترميز كامل (عبر PyAV المتوفر مع faster-whisper)."""
    try:
        import av
        with av.open(path) as container:
            if container.duration:
                return container.duration / 1_000_000.0
    except Exception:
        pass
    return 0.0


def collect_audio(paths) -> list[str]:
    """يحوّل قائمة ملفات/مجلدات إلى قائمة ملفات صوتية فريدة بالترتيب."""
    out: list[str] = []
    seen = set()

    def add(p: str):
        rp = os.path.abspath(p)
        if rp not in seen:
            seen.add(rp)
            out.append(rp)

    for p in paths:
        if os.path.isdir(p):
            for root, _dirs, files in os.walk(p):
                for name in sorted(files):
                    if os.path.splitext(name)[1].lower() in AUDIO_EXT:
                        add(os.path.join(root, name))
        elif os.path.isfile(p):
            if os.path.splitext(p)[1].lower() in AUDIO_EXT or True:
                add(p)
    return out
