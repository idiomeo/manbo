import json, sys, os
from faster_whisper import WhisperModel

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(BASE, "dub", "src16k.wav")
OUT = os.path.join(BASE, "dub", "segments_large.json")

model = WhisperModel(os.path.join(BASE, "whisper-large"), device="cpu", compute_type="int8")

segments, info = model.transcribe(
    SRC,
    language="zh",
    beam_size=5,
    vad_filter=True,
    vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=120),
    condition_on_previous_text=False,
    initial_prompt="以下是普通话的句子，包含标点符号。",
)

rows = []
for s in segments:
    txt = s.text.strip()
    if not txt:
        continue
    rows.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": txt})

json.dump(rows, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("segments:", len(rows), "duration:", round(info.duration, 1))
for r in rows:
    print(f"[{r['start']:7.2f} -> {r['end']:7.2f}] {r['text']}")
