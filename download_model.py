# -*- coding: utf-8 -*-
"""تنزيل النموذج مرة واحدة (يحتاج إنترنت مرة واحدة فقط)."""
from __future__ import annotations

import argparse
import os
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MODELS_DIR = os.path.join(APP_DIR, "models")

sys.path.insert(0, APP_DIR)
from transcriber import MODELS, DEFAULT_MODEL  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL, choices=list(MODELS))
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()

    from huggingface_hub import snapshot_download

    keys = list(MODELS) if args.all else [args.model]
    for key in keys:
        repo = MODELS[key]["repo"]
        print("تنزيل %s (%s) — %s" % (key, repo, MODELS[key]["size"]))
        path = snapshot_download(repo, cache_dir=MODELS_DIR,
                                 allow_patterns=["*.json", "*.txt", "*.bin"])
        print("تم: %s" % path)
    print("\nجاهز. بعد ذلك يعمل البرنامج بلا إنترنت.")


if __name__ == "__main__":
    main()
