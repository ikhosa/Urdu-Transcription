"""Audio -> raw transcript (Groq Whisper) -> guideline-formatted transcript (Gemini)."""
import os, subprocess, tempfile, glob
from groq import Groq
from google import genai
from google.genai import types
from rules import build_prompt

CHUNK_SECONDS = 600  # 10 min chunks keep each file far below Groq's size limit


def split_audio(src_path: str, workdir: str) -> list[str]:
    """Convert to 16 kHz mono MP3 (small) and cut into 10-minute pieces with ffmpeg."""
    out = os.path.join(workdir, "chunk_%03d.mp3")
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", src_path, "-vn", "-ac", "1", "-ar", "16000",
         "-b:a", "48k", "-f", "segment", "-segment_time", str(CHUNK_SECONDS), "-reset_timestamps", "1", out],
        check=True)
    return sorted(glob.glob(os.path.join(workdir, "chunk_*.mp3")))


def _stamp(sec: float) -> str:
    return f"{int(sec)//60:02d}:{int(sec)%60:02d}"


def whisper_transcribe(chunks, groq_key, model, language, progress=lambda f, m: None):
    client = Groq(api_key=groq_key)
    lines = []
    for i, path in enumerate(chunks):
        progress(i / max(len(chunks), 1), f"Transcribing part {i+1} of {len(chunks)}…")
        with open(path, "rb") as f:
            kw = dict(file=(os.path.basename(path), f.read()), model=model,
                      response_format="verbose_json", temperature=0.0)
            if language != "auto": kw["language"] = language
            res = client.audio.transcriptions.create(**kw)
        segs = getattr(res, "segments", None) or res.get("segments", [])
        for s in segs:
            start = (s["start"] if isinstance(s, dict) else s.start) + i * CHUNK_SECONDS
            text = (s["text"] if isinstance(s, dict) else s.text).strip()
            lines.append(f"[{_stamp(start)}] {text}")
    return "\n".join(lines)


def _split_text(text, limit=6000):
    parts, cur = [], ""
    for ln in text.splitlines():
        if len(cur) + len(ln) > limit and cur:
            parts.append(cur); cur = ""
        cur += ln + "\n"
    if cur.strip(): parts.append(cur)
    return parts


def apply_rules(raw, gemini_key, model, verbatim, timestamps, notes="", progress=lambda f, m: None):
    client = genai.Client(api_key=gemini_key)
    system = build_prompt(verbatim, timestamps) + (f"\nExtra notes from the user: {notes}" if notes else "")
    out = []
    parts = _split_text(raw)
    for i, part in enumerate(parts):
        progress(i / max(len(parts), 1), f"Applying guidelines {i+1} of {len(parts)}…")
        r = client.models.generate_content(
            model=model, contents="RAW TRANSCRIPT:\n" + part,
            config=types.GenerateContentConfig(system_instruction=system, temperature=0.1))
        out.append((r.text or "").strip())
    return "\n".join(out)


def run_pipeline(upload_bytes, filename, cfg, progress=lambda f, m: None):
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "input" + os.path.splitext(filename)[1])
        open(src, "wb").write(upload_bytes)
        progress(0.02, "Preparing audio…")
        chunks = split_audio(src, d)
        raw = whisper_transcribe(chunks, cfg["groq_key"], cfg["groq_model"], cfg["language"], progress)
    final = raw
    if cfg["use_gemini"]:
        final = apply_rules(raw, cfg["gemini_key"], cfg["gemini_model"], cfg["verbatim"],
                            cfg["timestamps"], cfg["notes"], progress)
    return raw, final
