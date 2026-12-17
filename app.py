import os
import streamlit as st
from engine import run_pipeline
from docx_export import to_docx

st.set_page_config(page_title="Urdu Audio Transcriber", page_icon="🎙️", layout="centered")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Naskh+Arabic:wght@400;700&display=swap');
.stTextArea textarea { direction: rtl; text-align: right; font-family: 'Noto Naskh Arabic', Arial, sans-serif;
  font-size: 1.25rem; line-height: 2; color:#111; background:#fff; border:2px solid #0B3D91; }
.stButton>button, .stDownloadButton>button { font-weight:700; font-size:1.05rem; padding:.6rem 1.2rem; }
h1 { color:#0B3D91; }
</style>""", unsafe_allow_html=True)


def secret(name, default=""):
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name, default)


st.title("🎙️ Urdu Audio Transcriber")
st.caption("Upload audio → get a guideline-formatted transcript → download as Word.")

with st.sidebar:
    st.header("Settings")
    verbatim = st.radio("Text format", ["Clean", "Full"], help="Clean verbatim removes fillers and stutters.")
    timestamps = st.checkbox("Add timestamps", value=False)
    language = st.selectbox("Spoken language", ["ur", "auto", "en", "hi"], format_func=lambda x: {
        "ur": "Urdu (with English words)", "auto": "Auto-detect", "en": "English", "hi": "Hindi"}[x])
    use_gemini = st.checkbox("Apply GoTranscript rules (Gemini)", value=True)
    notes = st.text_area("Extra notes (optional)", placeholder="e.g. Speaker names: Ali (host), Sara (guest)")
    st.divider()
    groq_key = st.text_input("Groq API key", value=secret("GROQ_API_KEY"), type="password")
    gemini_key = st.text_input("Gemini API key", value=secret("GEMINI_API_KEY"), type="password")
    groq_model = secret("GROQ_MODEL", "whisper-large-v3")
    gemini_model = secret("GEMINI_MODEL", "gemini-3.5-flash-lite")

file = st.file_uploader("Upload audio", type=["mp3", "wav", "m4a", "ogg", "flac", "mp4", "webm"])
if file:
    st.audio(file)

if st.button("Transcribe", type="primary", disabled=file is None):
    if not groq_key or (use_gemini and not gemini_key):
        st.error("Please add the required API key(s) in the sidebar.")
    else:
        bar = st.progress(0.0, text="Starting…")
        cfg = dict(groq_key=groq_key, groq_model=groq_model, gemini_key=gemini_key, gemini_model=gemini_model,
                   language=language, use_gemini=use_gemini, verbatim=verbatim, timestamps=timestamps, notes=notes)
        try:
            raw, final = run_pipeline(file.getvalue(), file.name, cfg, lambda f, m: bar.progress(min(f, 1.0), text=m))
            st.session_state["raw"], st.session_state["final"] = raw, final
            bar.progress(1.0, text="Done")
        except Exception as e:
            bar.empty(); st.error(f"Failed: {e}")

if "final" in st.session_state:
    st.subheader("Transcript (edit before downloading)")
    edited = st.text_area("transcript", st.session_state["final"], height=420, label_visibility="collapsed")
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ Download Word (.docx)", to_docx(edited), "transcript.docx",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    c2.download_button("⬇️ Download text (.txt)", edited, "transcript.txt")
    with st.expander("Raw recognition output (before rules)"):
        st.text(st.session_state["raw"])
    st.info("Always proof-read against the audio: speech recognition can mishear words, names and numbers.")
