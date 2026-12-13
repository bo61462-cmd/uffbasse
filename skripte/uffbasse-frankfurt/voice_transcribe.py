#!/usr/bin/env python3
"""Transcribe a Telegram voice message (.ogg/Opus) locally with faster-whisper.

Betreiber, 2026-12-11: "Wenn jemand eine Sprachnachricht schickt, selbständig
in eine Nachricht umwandeln und lesbar machen für alle."

Local only, no cloud: faster-whisper (CTranslate2) installed in
~/workspace/.pylibs, model cached under ~/workspace/.models/.
Default model "base" (multilingual, good enough for short German voice
notes; "tiny" is faster but noticeably worse on place names).

Usage:
  PYTHONPATH=~/workspace/.pylibs python3 voice_transcribe.py <audio.ogg>
  PYTHONPATH=~/workspace/.pylibs python3 voice_transcribe.py <audio.ogg> --model tiny

Output: one JSON line {ok, text, language, duration, segments[]}
Exit code 0 on success (text may be empty for silence), 1 on error.
"""
import argparse
import json
import os
import sys
from pathlib import Path

# Keep temp files off the small /tmp tmpfs.
os.environ.setdefault("TMPDIR", str(Path.home() / "workspace" / ".tmp"))

PYLIBS = Path.home() / "workspace" / ".pylibs"
if str(PYLIBS) not in sys.path:
    sys.path.insert(0, str(PYLIBS))

MODEL_DIR = Path.home() / "workspace" / ".models"


def decode_audio_ffmpeg(audio: Path):
    """Decode to 16 kHz mono float32 via ffmpeg.

    Bypasses PyAV: av 19.0.2 in .pylibs rejects faster-whisper's
    av.open(..., metadata_errors=...) call (verified 2026-12-11) and
    older av has no wheel for this Python.
    """
    import subprocess

    import numpy as np

    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio),
         "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
        capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg decode failed: {proc.stderr.decode(errors='replace')[:300]}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def transcribe(audio: Path, model_name: str = "base", language: str = "de") -> dict:
    from faster_whisper import WhisperModel

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    # Prefer the locally cached model directory: the huggingface_hub
    # download path is broken in this environment (httpx2/brotli
    # TypeError, verified 2026-12-11), so model files were fetched
    # directly into ~/workspace/.models/faster-whisper-<name>/.
    local = MODEL_DIR / f"faster-whisper-{model_name}"
    source = str(local) if (local / "model.bin").is_file() else model_name
    model = WhisperModel(
        source,
        device="cpu",
        compute_type="int8",
        download_root=str(MODEL_DIR),
    )
    segments, info = model.transcribe(
        decode_audio_ffmpeg(audio),
        language=language or None,
        vad_filter=True,
        beam_size=5,
    )
    seg_list = [
        {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
        for s in segments
    ]
    text = " ".join(s["text"] for s in seg_list if s["text"]).strip()
    return {
        "ok": True,
        "text": text,
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "duration": round(info.duration, 2),
        "model": model_name,
        "segments": seg_list,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--model", default="base")
    parser.add_argument("--language", default="de")
    args = parser.parse_args()
    if not args.audio.is_file():
        print(json.dumps({"ok": False, "error": f"audio not found: {args.audio}"}))
        return 1
    try:
        out = transcribe(args.audio, args.model, args.language)
    except Exception as exc:  # honest error, never invent a transcript
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
        return 1
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
