import json, os, sys, time, urllib.request

text = sys.argv[1] if len(sys.argv) > 1 else "大家好，我是曼波"
ROOT = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "output", "out.wav")
ref_text = sys.argv[3] if len(sys.argv) > 3 else "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。"
speed = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0

payload = {
    "text": text,
    "text_language": "zh",
    "refer_wav_path": os.path.join(ROOT, "GPT-SoVITS", "refer.wav"),
    "prompt_text": ref_text,
    "prompt_language": "zh",
    "top_k": 15,
    "top_p": 0.9,
    "temperature": 0.9,
    "speed": speed,
}

data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request("http://127.0.0.1:9880/", data=data, headers={"Content-Type": "application/json"})

t0 = time.time()
with urllib.request.urlopen(req, timeout=900) as r:
    audio = r.read()
    print("status", r.status, "bytes", len(audio), "elapsed", round(time.time() - t0, 1), "s")
with open(out, "wb") as f:
    f.write(audio)
print("saved", out)
