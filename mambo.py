"""曼波本地配音 - 一键合成工具

用法：
    mambo.bat                 交互输入文字
    mambo.bat 你要读的文字      直接合成
"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
API = "http://127.0.0.1:9880"
REF_TEXT = "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。"
REF_WAV = os.path.join(ROOT, "GPT-SoVITS", "refer.wav")
OUT_DIR = os.path.join(ROOT, "output")


def online():
    try:
        urllib.request.urlopen(API + "/docs", timeout=3)
        return True
    except Exception:
        return False


def start_engine():
    py = os.path.join(ROOT, "venv", "Scripts", "python.exe")
    args = [
        py, "api.py", "-a", "127.0.0.1", "-p", "9880", "-d", "cpu", "-fp",
        "-s", os.path.join(ROOT, "models", "manbo_e8_s168.pth"),
        "-g", os.path.join(ROOT, "models", "manbo-e10.ckpt"),
        "-dr", REF_WAV, "-dl", "zh",
    ]
    log = open(os.path.join(ROOT, "api.log"), "a", encoding="utf-8", errors="ignore")
    subprocess_flags = 0x00000008  # DETACHED_PROCESS
    import subprocess
    subprocess.Popen(args, cwd=os.path.join(ROOT, "GPT-SoVITS"),
                     stdout=log, stderr=subprocess.STDOUT,
                     creationflags=subprocess_flags)
    print("正在启动曼波语音引擎（首次约 40 秒）...", flush=True)
    for _ in range(180):
        if online():
            print("引擎就绪。", flush=True)
            return True
        time.sleep(1)
    print("引擎启动超时，请查看 api.log。")
    return False


def synth(text, out_path, speed=1.0):
    payload = {
        "text": text,
        "text_language": "zh",
        "refer_wav_path": REF_WAV,
        "prompt_text": REF_TEXT,
        "prompt_language": "zh",
        "top_k": 15,
        "top_p": 0.9,
        "temperature": 0.9,
        "speed": speed,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(API + "/", data=data,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=900) as r:
        audio = r.read()
    with open(out_path, "wb") as f:
        f.write(audio)
    print(f"已生成 {out_path}（{len(audio)/1024:.0f} KB，耗时 {time.time()-t0:.1f}s）")
    return out_path


def main():
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    else:
        text = input("请输入要读的文字：").strip()
    if not text:
        print("没有输入文字。")
        return 1

    print(f"文字：{text}")
    try:
        speed = float(os.environ.get("MAMBO_SPEED", "1.0"))
    except ValueError:
        speed = 1.0

    if not online():
        if not start_engine():
            return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    name = time.strftime("%Y%m%d-%H%M%S") + ".wav"
    path = synth(text, os.path.join(OUT_DIR, name), speed)

    try:
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME)
    except Exception:
        os.startfile(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
