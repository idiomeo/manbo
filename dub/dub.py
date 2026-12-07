import json, os, sys, time, subprocess, urllib.request
import numpy as np
import soundfile as sf

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUB = os.path.join(BASE, "dub")
PARTS = os.path.join(DUB, "parts")
os.makedirs(PARTS, exist_ok=True)
SR = 32000

API = "http://127.0.0.1:9880/"
REF_WAV = os.path.join(BASE, "GPT-SoVITS", "refer.wav")
REF_TEXT = "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。"

TEMPERATURE = float(os.environ.get("MAMBO_TEMP", "0.9"))
TOP_K = int(os.environ.get("MAMBO_TOPK", "15"))


def tts(text, out, speed=1.0, retry=3):
    payload = {
        "text": text,
        "text_language": "zh",
        "refer_wav_path": REF_WAV,
        "prompt_text": REF_TEXT,
        "prompt_language": "zh",
        "top_k": TOP_K,
        "top_p": 0.9,
        "temperature": TEMPERATURE,
        "speed": speed,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last = None
    for i in range(retry):
        try:
            req = urllib.request.Request(API, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                audio = r.read()
            if len(audio) < 2000:
                raise RuntimeError("empty response %d bytes" % len(audio))
            with open(out, "wb") as f:
                f.write(audio)
            return True
        except Exception as e:
            last = e
            time.sleep(1.5)
    print("  !! TTS failed:", text[:20], last)
    return False


def dur_of(path):
    info = sf.info(path)
    return info.frames / info.samplerate


def stretch(src, dst, tempo):
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", src,
         "-filter:a", "atempo=%.4f" % tempo, "-ar", str(SR), "-ac", "1", dst],
        check=True)


def main():
    seg_file = os.path.join(DUB, "segments_fixed.json")
    segs = json.load(open(seg_file, encoding="utf-8"))
    total = float(json.load(open(os.path.join(DUB, "meta.json"), encoding="utf-8"))["duration"])
    speed = float(os.environ.get("DUB_SPEED", "1.0"))

    track = np.zeros(int((total + 2) * SR), dtype=np.float32)
    report = []

    for i, s in enumerate(segs):
        idx = i + 1
        raw = os.path.join(PARTS, "%03d_raw.wav" % idx)
        fit = os.path.join(PARTS, "%03d_fit.wav" % idx)
        if not os.path.exists(raw):
            t0 = time.time()
            ok = tts(s["text"], raw, speed)
            if not ok:
                report.append((idx, s["text"], 0.0, 0.0, 0.0, "FAIL"))
                continue
            print("[%02d/%d] %.1fs %s" % (idx, len(segs), time.time() - t0, s["text"][:24]))
        else:
            print("[%02d/%d] cached %s" % (idx, len(segs), s["text"][:24]))

        d = dur_of(raw)
        nxt = segs[i + 1]["start"] if i + 1 < len(segs) else total
        slot = max(0.6, nxt - s["start"] + 0.30)
        tempo = 1.0
        if d > slot:
            tempo = min(1.55, d / slot)
            stretch(raw, fit, tempo)
            d = dur_of(fit)
        else:
            stretch(raw, fit, 1.0)
            d = dur_of(fit)

        y, sr = sf.read(fit, dtype="float32")
        if sr != SR:
            raise RuntimeError("sr mismatch")
        a = int(s["start"] * SR)
        b = a + len(y)
        if b > len(track):
            track = np.pad(track, (0, b - len(track)))
        track[a:b] += y
        report.append((idx, s["text"], s["start"], d, tempo, "ok"))

    peak = float(np.abs(track).max())
    if peak > 0.97:
        track *= 0.97 / peak
    out = os.path.join(DUB, "dub_raw.wav")
    sf.write(out, track, SR)
    print("mixed ->", out, "peak", round(peak, 3), "len", round(len(track) / SR, 2))

    json.dump([{"i": r[0], "text": r[1], "start": r[2], "dur": round(r[3], 2),
                "tempo": round(r[4], 2), "st": r[5]} for r in report],
              open(os.path.join(DUB, "report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)

    fits = [r[4] for r in report if r[5] == "ok"]
    print("segments:", len(fits), "avg tempo %.2f" % (sum(fits) / max(1, len(fits))),
          "max %.2f" % max(fits) if fits else "")


if __name__ == "__main__":
    main()
