"""视频人声转曼波：抽音轨 -> 识别 -> 逐句合成 -> 按原时间轴对齐 -> 封装回视频

作为库使用：
    from video2mambo import convert
    convert(video, out, speed=1.0, temperature=0.9,
            progress=lambda pct, msg: ..., cancel=lambda: False)

命令行使用：
    python video2mambo.py <视频路径> [输出路径] [--speed=1.0] [--temp=0.9]
或双击 视频转曼波.bat 并把视频拖到它上面。
"""
import gc, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request

import numpy as np
import soundfile as sf

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "http://127.0.0.1:9880/"
REF_WAV = os.path.join(BASE, "GPT-SoVITS", "refer.wav")
REF_TEXT = "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。"
SR = 32000
FFMPEG_DIR = os.path.join(BASE, "ffmpeg", "bin")
LOG_DIR = os.path.join(BASE, "logs")

SPLIT_PUNCT = "。！？；：，、"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW


class Cancelled(Exception):
    pass


def log(msg):
    print(msg, flush=True)


def tool(name):
    """优先用安装目录里自带的 ffmpeg，其次用系统 PATH。"""
    exe = os.path.join(FFMPEG_DIR, name + (".exe" if os.name == "nt" else ""))
    return exe if os.path.isfile(exe) else name


FFMPEG = tool("ffmpeg")
FFPROBE = tool("ffprobe")


def whisper_dir():
    """优先用大模型，其次小模型。"""
    for name in ("whisper-large", "whisper-small"):
        p = os.path.join(BASE, name)
        if os.path.isdir(p):
            return p
    raise RuntimeError("缺少语音识别模型（whisper-large / whisper-small），请重新运行安装包")


def dump_ffmpeg_log(cmd, stderr):
    """把 ffmpeg 的诊断输出留档，方便排查；正常流程里它只是硬件编码器探测日志。"""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, "ffmpeg.log"), "a", encoding="utf-8", errors="ignore") as f:
            f.write("\n[%s] %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), cmd[0], stderr))
    except Exception:
        pass


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="ignore", creationflags=NO_WINDOW)
    if p.returncode != 0:
        dump_ffmpeg_log(cmd, p.stderr or "")
        raise RuntimeError("命令失败: %s\n%s" % (cmd[0], (p.stderr or "")[-800:]))


def probe(video):
    p = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-show_entries", "stream=codec_type,width,height", "-of", "json", video],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
        creationflags=NO_WINDOW)
    info = json.loads(p.stdout or "{}")
    kinds = [s.get("codec_type") for s in info.get("streams", [])]
    if "audio" not in kinds:
        raise RuntimeError("这个文件没有音轨，无法转换")
    w = h = 0
    for s in info.get("streams", []):
        if s.get("codec_type") == "video":
            w, h = s.get("width", 0), s.get("height", 0)
            break
    return float(info["format"]["duration"]), w, h


def extract(video, wav16):
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", video,
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav16])


def transcribe(wav):
    from faster_whisper import WhisperModel
    m = WhisperModel(whisper_dir(), device="cpu", compute_type="int8")
    try:
        segs, _ = m.transcribe(
            wav, language="zh", beam_size=5, vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400, speech_pad_ms=120),
            condition_on_previous_text=False,
            initial_prompt="以下是普通话的句子，包含标点符号。")
        rows = []
        for s in segs:
            t = s.text.strip()
            if t:
                rows.append({"start": round(s.start, 3), "end": round(s.end, 3), "text": t})
        return rows
    finally:
        del m
        gc.collect()


def normalize_text(t):
    for a, b in [(",", "，"), (".", "。"), ("!", "！"), ("?", "？"), (";", "；"), (":", "：")]:
        t = t.replace(a, b)
    return re.sub(r"[ \t]+", "", t)


def split_segments(segs, maxdur=9.0):
    out = []
    for seg in segs:
        text = normalize_text(seg["text"])
        span = seg["end"] - seg["start"]
        parts = [p.strip() for p in re.findall(
            r"[^%s]+[%s]?" % (SPLIT_PUNCT, SPLIT_PUNCT), text) if p.strip()]
        merged = []
        for p in parts:
            if merged and len(merged[-1]) < 8:
                merged[-1] += p
            else:
                merged.append(p)
        if span <= maxdur or len(merged) < 2:
            out.append({"start": seg["start"], "end": seg["end"], "text": text})
            continue
        counts = [len(p) for p in merged]
        tot = sum(counts)
        cur = seg["start"]
        for p, c in zip(merged, counts):
            d = span * c / tot
            out.append({"start": round(cur, 3), "end": round(cur + d, 3), "text": p})
            cur += d
    return [s for s in out if len(re.sub(r"[^\w]", "", s["text"])) >= 2]


def tts(text, out, speed=1.0, temperature=0.9, retry=3):
    payload = {
        "text": text, "text_language": "zh",
        "refer_wav_path": REF_WAV, "prompt_text": REF_TEXT, "prompt_language": "zh",
        "top_k": 15, "top_p": 0.9, "temperature": temperature, "speed": speed,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    err = None
    for _ in range(retry):
        try:
            req = urllib.request.Request(API, data=data,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                audio = r.read()
            if len(audio) < 2000:
                raise RuntimeError("引擎返回空音频")
            open(out, "wb").write(audio)
            return True
        except Exception as e:
            err = e
            time.sleep(1.5)
    log("  !! 合成失败: %s (%s)" % (text[:18], err))
    return False


def stretch(src, dst, tempo):
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
         "-filter:a", "atempo=%.4f" % tempo, "-ar", str(SR), "-ac", "1", dst])


def engine_online():
    try:
        urllib.request.urlopen(API + "docs", timeout=3)
        return True
    except Exception:
        return False


# ---------- 分句缓存 ----------
# 缓存必须和「具体哪个源文件 + 哪句话 + 什么语速语气」绑定。
# 旧版本把缓存放在 源文件目录/mambo_tmp/parts 下、按 001_raw.wav 这种序号命名，
# 于是同一文件夹里的另一个视频会直接命中上一个视频的分句音频，
# 结果就是「拖进 B 视频，出来的还是 A 的曼波音」。下面改为按指纹分目录 + 按文本命名。

CACHE_ROOT = "mambo_tmp"
CACHE_KEEP = 6          # 最多保留几份缓存目录
CACHE_MAX_AGE = 7 * 86400  # 超过 7 天的缓存顺手清掉


def source_key(video, speed, temperature):
    """源文件指纹：绝对路径 + 大小 + 修改时间 + 语速 + 语气。任一项变化都会换目录。"""
    st = os.stat(video)
    raw = "%s|%d|%d|%.4f|%.4f" % (
        os.path.abspath(video), st.st_size, int(st.st_mtime), speed, temperature)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def text_key(text):
    """分句指纹：同一序号下文字变了也不会误用旧音频。"""
    return hashlib.md5(text.encode("utf-8")).hexdigest()[:8]


def prune_cache(root, keep):
    """清掉旧版遗留的共享缓存，并限制缓存目录数量/年龄。只动自己建的 mambo_tmp。"""
    try:
        for name in os.listdir(root):
            p = os.path.join(root, name)
            if p == keep:
                continue
            # 旧版遗留：直接放在 mambo_tmp 根下的 parts/ 与各种 wav/json
            if name == "parts" or os.path.isfile(p):
                if name == "parts":
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
        dirs = []
        for name in os.listdir(root):
            p = os.path.join(root, name)
            if os.path.isdir(p) and p != keep:
                dirs.append((os.path.getmtime(p), p))
        dirs.sort(reverse=True)
        now = time.time()
        for i, (mtime, p) in enumerate(dirs):
            if i >= CACHE_KEEP - 1 or now - mtime > CACHE_MAX_AGE:
                shutil.rmtree(p, ignore_errors=True)
    except Exception:
        pass


def prepare_cache(video, speed, temperature):
    """为本次转换准备独占的缓存目录，返回 (tmp, parts)。"""
    root = os.path.join(os.path.dirname(video), CACHE_ROOT)
    key = source_key(video, speed, temperature)
    tmp = os.path.join(root, key)
    parts = os.path.join(tmp, "parts")
    os.makedirs(parts, exist_ok=True)

    st = os.stat(video)
    meta = {"source": os.path.abspath(video), "size": st.st_size,
            "mtime": int(st.st_mtime), "speed": speed,
            "temperature": temperature, "key": key}
    metap = os.path.join(tmp, "meta.json")
    old = {}
    try:
        with open(metap, encoding="utf-8") as f:
            old = json.load(f)
    except Exception:
        old = {}
    if old and old.get("key") != key:
        # 理论上不会发生（目录名就是指纹），留一层保险
        shutil.rmtree(parts, ignore_errors=True)
        os.makedirs(parts, exist_ok=True)
    with open(metap, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    prune_cache(root, tmp)
    return tmp, parts


def ensure_engine():
    if engine_online():
        log("引擎已在线")
        return True
    log("引擎未启动，正在后台拉起（首次约 40 秒）…")
    try:
        from runtime import python_exe, child_env
        py = python_exe()
        env = child_env()
    except Exception:
        py = os.path.join(BASE, "venv", "Scripts", "python.exe")
        env = None
    flags = (0x00000008 | 0x00000200 | NO_WINDOW) if os.name == "nt" else 0
    subprocess.Popen(
        [py, "api.py", "-a", "127.0.0.1", "-p", "9880", "-d", "cpu", "-fp",
         "-s", os.path.join(BASE, "models", "manbo_e8_s168.pth"),
         "-g", os.path.join(BASE, "models", "manbo-e10.ckpt"),
         "-dr", REF_WAV, "-dl", "zh"],
        cwd=os.path.join(BASE, "GPT-SoVITS"),
        stdout=open(os.path.join(BASE, "api.log"), "w", encoding="utf-8", errors="ignore"),
        stderr=subprocess.STDOUT, creationflags=flags, env=env)
    for _ in range(90):
        if engine_online():
            log("引擎已就绪")
            return True
        time.sleep(2)
    return False


def convert(video, out=None, speed=1.0, temperature=0.9, progress=None, cancel=None):
    """把视频里的人声换成曼波，返回结果字典。"""

    def rep(pct, msg):
        if progress:
            progress(int(max(0, min(100, pct))), msg)

    def check():
        if cancel and cancel():
            raise Cancelled()

    video = os.path.abspath(video)
    if not os.path.exists(video):
        raise RuntimeError("找不到文件: %s" % video)
    if not out:
        stem, _ = os.path.splitext(video)
        out = stem + "-曼波.mp4"

    rep(1, "读取视频信息…")
    total, w, h = probe(video)
    has_video = bool(w and h)
    if not has_video and out.lower().endswith((".mp4", ".mkv", ".mov")):
        # 纯音频输入：不封装视频容器，直接出 m4a
        out = os.path.splitext(out)[0] + ".m4a"

    tmp, parts = prepare_cache(video, speed, temperature)

    rep(3, "抽取音轨…")
    wav16 = os.path.join(tmp, "src16k.wav")
    extract(video, wav16)
    check()

    rep(7, "识别语音（首次需加载模型，约 20 秒）…")
    raw = transcribe(wav16)
    segs = split_segments(raw)
    json.dump(segs, open(os.path.join(tmp, "segments.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if not segs:
        raise RuntimeError("没有识别到人声，这个视频可能没有人说话")
    check()

    if not ensure_engine():
        raise RuntimeError("语音引擎启动失败，请查看 api.log")

    rep(15, "合成配音 0/%d…" % len(segs))
    track = np.zeros(int((total + 2) * SR), dtype=np.float32)
    ok = 0
    reused = 0
    t0 = time.time()
    for i, s in enumerate(segs):
        check()
        idx = i + 1
        # 文件名带文本指纹：换了视频/换了识别结果都不会撞车
        stem = "%03d_%s" % (idx, text_key(s["text"]))
        rawp = os.path.join(parts, stem + "_raw.wav")
        fitp = os.path.join(parts, stem + "_fit.wav")
        if not os.path.exists(rawp):
            if not tts(s["text"], rawp, speed, temperature):
                continue
        else:
            reused += 1
        d = sf.info(rawp).duration
        nxt = segs[i + 1]["start"] if i + 1 < len(segs) else total
        slot = max(0.6, nxt - s["start"] + 0.30)
        tempo = min(1.55, d / slot) if d > slot else 1.0
        stretch(rawp, fitp, tempo)
        y, _ = sf.read(fitp, dtype="float32")
        a = int(s["start"] * SR)
        b = a + len(y)
        if b > len(track):
            track = np.pad(track, (0, b - len(track)))
        track[a:b] += y
        ok += 1
        if idx % 3 == 0 or idx == len(segs):
            rep(15 + 68.0 * idx / len(segs),
                "合成配音 %d/%d（已用 %.0f 秒）" % (idx, len(segs), time.time() - t0))

    if ok == 0:
        raise RuntimeError("所有句子都合成失败，请查看 api.log")
    if reused:
        log("  本次复用 %d 句缓存，新合成 %d 句" % (reused, ok - reused))

    peak = float(np.abs(track).max())
    if peak > 0.97:
        track *= 0.97 / peak
    mixp = os.path.join(tmp, "mix.wav")
    sf.write(mixp, track, SR)

    rep(87, "封装视频…")
    normp = os.path.join(tmp, "mix_norm.wav")
    run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", mixp,
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=44100", "-ac", "1", normp])
    # 视频流直接 copy，不经过任何硬件编码器；音频用 ffmpeg 内置 aac 编码器
    if has_video:
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", video, "-i", normp,
             "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
             "-shortest", "-movflags", "+faststart", out])
    else:
        # 纯音频源：只出音频，不套视频容器
        run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", normp,
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])

    rep(100, "完成")
    return {"out": out, "duration": total, "segments": len(segs), "ok": ok,
            "width": w, "height": h, "elapsed": round(time.time() - t0, 1)}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    speed, temp = 1.0, 0.9
    for a in sys.argv[1:]:
        if a.startswith("--speed"):
            speed = float(a.split("=", 1)[1]) if "=" in a else speed
        if a.startswith("--temp"):
            temp = float(a.split("=", 1)[1]) if "=" in a else temp

    if not args:
        print("=" * 46)
        print("  视频转曼波：把视频里的人声换成曼波")
        print("=" * 46)
        print()
        print("把视频文件拖到这个窗口里，或直接粘贴路径，然后回车。")
        print()
        raw = input("视频路径: ").strip().strip('"').strip("'")
        if not raw:
            print("没有输入路径，退出。")
            return 1
        args = [raw]

    video = os.path.abspath(args[0])
    if not os.path.exists(video):
        print("找不到文件:", video)
        return 1
    out = args[1] if len(args) > 1 else os.path.splitext(video)[0] + "-曼波.mp4"

    total, _, _ = probe(video)
    print("视频时长 %.1f 秒" % total)
    res = convert(video, out, speed, temp,
                  progress=lambda p, m: print("  %s" % m),
                  cancel=lambda: False)
    print("成功 %(ok)d/%(segments)d 句，用时 %(elapsed).1f 秒" % res)
    print("完成 -> %s" % res["out"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
