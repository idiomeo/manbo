# -*- coding: utf-8 -*-
"""回归测试：同一文件夹里的两个视频，不能互相复用人声缓存。

历史 BUG：缓存目录是「源文件所在文件夹/mambo_tmp」，分句音频按 001_raw.wav 命名，
于是拖进 B 视频时，A 视频已合成的分句会被直接命中，成品听起来仍是 A 的声音。

跑法（项目根目录）：
    venv\\Scripts\\python.exe tests\\test_cache_isolation.py
也可指定被测文件，用来对比旧版本：
    venv\\Scripts\\python.exe tests\\test_cache_isolation.py <video2mambo.py 路径>
"""
import importlib.util
import os
import shutil
import sys
import tempfile

import numpy as np
import soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dub", "video2mambo.py")
SR = 32000

VIDEO_A = {"duration": 3.0, "segs": [("A 的第一句话。", 0.0, 1.0),
                                     ("A 的第二句话。", 1.2, 2.2)]}
VIDEO_B = {"duration": 3.0, "segs": [("B 的第一句话。", 0.0, 1.0),
                                     ("B 的第二句话。", 1.2, 2.2)]}
# 用振幅给每句话打标记，便于在成品音轨里认出这句话到底是谁合成的
MARK = {"A的第一句话。": 0.20, "A的第二句话。": 0.30,
        "B的第一句话。": 0.55, "B的第二句话。": 0.65}


def load_module(path):
    spec = importlib.util.spec_from_file_location("v2m_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["v2m_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    m = load_module(TARGET)
    calls = []

    def fake_probe(video):
        return (VIDEO_A if "a.mp4" in video else VIDEO_B)["duration"], 640, 360

    def fake_extract(video, wav16):
        sf.write(wav16, np.zeros(16000 * 3, dtype=np.float32), 16000)

    current = {"tag": "a"}

    def fake_transcribe(wav):
        data = VIDEO_A if current["tag"] == "a" else VIDEO_B
        return [{"start": s, "end": e, "text": t} for t, s, e in data["segs"]]

    def fake_tts(text, out, speed=1.0, temperature=0.9, retry=3):
        calls.append(text)
        sf.write(out, np.full(int(0.5 * SR), MARK[text], dtype=np.float32), SR)
        return True

    m.probe = fake_probe
    m.extract = fake_extract
    m.transcribe = fake_transcribe
    m.tts = fake_tts
    m.ensure_engine = lambda: True
    m.stretch = lambda src, dst, tempo: shutil.copyfile(src, dst)
    m.run = lambda cmd: None  # 跳过封装，只看 mix.wav

    tmpdir = tempfile.mkdtemp(prefix="mambo_test_")
    try:
        a = os.path.join(tmpdir, "a.mp4")
        b = os.path.join(tmpdir, "b.mp4")
        for p in (a, b):
            with open(p, "wb") as f:
                f.write(p.encode())

        # 模拟旧版遗留的共享缓存（一个合法但属于别人的分句音频）
        legacy = os.path.join(tmpdir, "mambo_tmp", "parts")
        os.makedirs(legacy, exist_ok=True)
        sf.write(os.path.join(legacy, "001_raw.wav"),
                 np.full(SR // 2, 0.90, dtype=np.float32), SR)

        def run_convert(path, tag):
            current["tag"] = tag
            res = m.convert(path, os.path.join(tmpdir, tag + "-out.mp4"), 1.0, 0.9)
            if hasattr(m, "source_key"):
                mix = os.path.join(tmpdir, "mambo_tmp",
                                   m.source_key(path, 1.0, 0.9), "mix.wav")
            else:
                mix = os.path.join(tmpdir, "mambo_tmp", "mix.wav")
            y, _ = sf.read(mix, dtype="float32")
            got = []
            for _, s, _e in (VIDEO_A if tag == "a" else VIDEO_B)["segs"]:
                seg = y[int(s * SR):int(s * SR) + SR // 4]
                got.append(round(float(np.abs(seg).max()), 2))
            return res, got, mix

        res_a, got_a, _ = run_convert(a, "a")
        res_b, got_b, _ = run_convert(b, "b")

        print("A 成品分句振幅:", got_a, "期望 [0.2, 0.3]")
        print("B 成品分句振幅:", got_b, "期望 [0.55, 0.65]")

        dirs = [d for d in os.listdir(os.path.join(tmpdir, "mambo_tmp"))
                if os.path.isdir(os.path.join(tmpdir, "mambo_tmp", d))]
        print("缓存目录:", dirs)

        fails = []
        if got_a != [0.2, 0.3]:
            fails.append("A 的分句音频不对: %s" % got_a)
        if got_b != [0.55, 0.65]:
            fails.append("B 复用了 A 的分句音频（BUG 未修复）: %s" % got_b)
        if len(dirs) != 2:
            fails.append("两个源文件应各有独立缓存目录，实际: %s" % dirs)
        if os.path.exists(os.path.join(tmpdir, "mambo_tmp", "parts")):
            fails.append("旧版共享缓存 parts/ 未被清理")
        if res_a["ok"] != 2 or res_b["ok"] != 2:
            fails.append("分句合成数量异常: %s / %s" % (res_a["ok"], res_b["ok"]))

        # 同一文件重复转换应命中缓存、不重复请求引擎
        before = len(calls)
        run_convert(a, "a")
        if len(calls) != before:
            fails.append("重复转换同一文件未复用缓存，多合成 %d 句" % (len(calls) - before))

        # 改了语速就该重新合成
        current["tag"] = "a"
        m.convert(a, os.path.join(tmpdir, "a-fast.mp4"), 1.2, 0.9)
        if len(calls) == before:
            fails.append("改语速后仍复用旧缓存")

        if fails:
            print("\n失败:")
            for f in fails:
                print("  -", f)
            return 1
        print("\n通过：缓存按源文件隔离，B 不再复用 A 的声音")
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
