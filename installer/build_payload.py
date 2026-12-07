# -*- coding: utf-8 -*-
"""组装安装包 payload：独立 Python 运行时 + 依赖 + 引擎 + 模型 + ffmpeg + 程序代码。

用法（在项目根目录执行，需已装好 venv 依赖）：
    python installer/build_payload.py
完成后用 ISCC 编译 installer/mambo.iss。

说明：
  · venv 不可直接搬迁（pyvenv.cfg 里是绝对路径），所以用一份独立的 CPython
    发行版放在 payload/python，再把 venv 的 site-packages 拷过去。
  · 会剔除 PySide6 里没用到的 WebEngine/Qml/翻译等大块，减小安装包体积。
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INST = os.path.join(ROOT, "installer")
PAYLOAD = os.path.join(INST, "payload")
VENV_SP = os.path.join(ROOT, "venv", "Lib", "site-packages")
FFMPEG_SRC = os.path.join(ROOT, "ffmpeg", "bin")

DROP_IN_PYSIDE = [
    "resources", "translations", "qml", "opengl32sw.dll",
    "Qt6WebEngineCore.dll", "Qt6WebEngineQuick.dll", "Qt6WebEngineWidgets.dll",
    "QtWebEngineCore.pyd", "QtWebEngineQuick.pyd", "QtWebEngineWidgets.pyd",
    "Qt6Qml.dll", "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll", "Qt6Quick.dll",
    "Qt6QuickWidgets.dll", "Qt6QuickControls2.dll",
    "QtQml.pyd", "QtQuick.pyd", "QtQuickWidgets.pyd",
    "Qt6Test.dll", "QtTest.pyd", "Qt6Designer.dll", "QtDesigner.pyd",
]

DROP_IN_TORCH = ["test", "include"]


def copy_tree(src, dst, skip_dirs=(), skip_files=()):
    if not os.path.isdir(src):
        print("  ! 跳过（不存在）:", src)
        return
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in skip_dirs and d != "__pycache__"]
        rel = os.path.relpath(base, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for f in files:
            if f in skip_files or f.endswith(".pyc"):
                continue
            s, t = os.path.join(base, f), os.path.join(target, f)
            if os.path.exists(t) and os.path.getsize(s) == os.path.getsize(t):
                continue
            shutil.copy2(s, t)


def find_base_python():
    cands = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "uv", "python",
                     "cpython-3.10.20-windows-x86_64-none"),
        os.path.join(os.environ.get("APPDATA", ""), "uv", "python",
                     "cpython-3.10.20-windows-x86_64-none"),
    ]
    for c in cands:
        if os.path.isfile(os.path.join(c, "python.exe")):
            return c
    raise SystemExit("找不到独立 CPython 3.10（可用 uv python install 3.10 安装）")


def main():
    print("[1/6] 独立 Python 运行时")
    py_dst = os.path.join(PAYLOAD, "python")
    if not os.path.isfile(os.path.join(py_dst, "python.exe")):
        copy_tree(find_base_python(), py_dst, skip_dirs=("Lib",))

    print("[2/6] 依赖包 site-packages")
    sp_dst = os.path.join(py_dst, "Lib", "site-packages")
    copy_tree(VENV_SP, sp_dst, skip_files=("_virtualenv.pth", "_virtualenv.py"))
    for name in DROP_IN_PYSIDE:
        p = os.path.join(sp_dst, "PySide6", name)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.isfile(p):
            os.remove(p)
    for name in DROP_IN_TORCH:
        p = os.path.join(sp_dst, "torch", name)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    for junk in ("__pycache__", "tests", "test"):
        p = os.path.join(sp_dst, "PySide6", junk)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)

    print("[3/6] 程序代码")
    for f in os.listdir(ROOT):
        if f.endswith(".py") or f.endswith(".bat") or f in ("README.md", "LICENSE"):
            shutil.copy2(os.path.join(ROOT, f), os.path.join(PAYLOAD, f))
    copy_tree(os.path.join(ROOT, "dub"), os.path.join(PAYLOAD, "dub"),
              skip_dirs=("parts",),
              skip_files=("meta.json", "report.json", "segments.json",
                          "segments_fixed.json", "segments_large.json",
                          "src16k.wav", "dub_raw.wav", "dub_norm.wav", "dub.log"))
    print("[4/6] GPT-SoVITS 引擎")
    # pretrained_models 单独放到 __pretrained__，见下方说明
    copy_tree(os.path.join(ROOT, "GPT-SoVITS"), os.path.join(PAYLOAD, "GPT-SoVITS"),
              skip_dirs=(".git", ".github", "pretrained_models"))

    print("[5/6] 音色模型 / 识别模型 / ffmpeg")
    # 体积大的模型目录在 payload 里改用 __xxx__ 命名，安装时再用 DestDir 放回原名。
    # 原因：Inno Setup 的 Excludes 通配符会跨越反斜杠、在任何层级命中，
    # 写成 "models\*" 会把 site-packages 里的 tokenizers\models、transformers\models
    # 一并排除，装完 transformers/faster-whisper 直接 ImportError。
    # 换成 __models__ 这种不会撞名的目录名，[Files] 里就不用任何 Excludes 了。
    copy_tree(os.path.join(ROOT, "models"), os.path.join(PAYLOAD, "__models__"))
    copy_tree(os.path.join(ROOT, "GPT-SoVITS", "GPT_SoVITS", "pretrained_models"),
              os.path.join(PAYLOAD, "__pretrained__"))
    # 只内置 whisper-small：large 有 2.9G，装进安装包会把体积翻倍。
    # 需要更高识别精度时，用户自行把 whisper-large 目录放进安装目录即可（程序优先用它）。
    whisper_dirs = ["whisper-small"]
    if os.environ.get("MAMBO_WHISPER", "").lower() == "large":
        whisper_dirs = ["whisper-large"]
    for wh in whisper_dirs:
        if os.path.isdir(os.path.join(ROOT, wh)):
            copy_tree(os.path.join(ROOT, wh), os.path.join(PAYLOAD, "__whisper__"))

    # 清掉旧布局留下的同名目录，避免同一批文件被打进安装包两次
    for old in (os.path.join(PAYLOAD, "models"),
                os.path.join(PAYLOAD, "whisper-small"),
                os.path.join(PAYLOAD, "whisper-large"),
                os.path.join(PAYLOAD, "GPT-SoVITS", "GPT_SoVITS", "pretrained_models")):
        if os.path.isdir(old):
            shutil.rmtree(old, ignore_errors=True)

    if os.path.isdir(FFMPEG_SRC):
        copy_tree(FFMPEG_SRC, os.path.join(PAYLOAD, "ffmpeg", "bin"),
                  skip_files=tuple(f for f in os.listdir(FFMPEG_SRC)
                                   if not f.lower().startswith(("ffmpeg", "ffprobe"))))
    else:
        have = os.path.join(PAYLOAD, "ffmpeg", "bin", "ffmpeg.exe")
        print("  ! 项目内没有 ffmpeg/bin，%s" %
              ("沿用 payload 里已有的 ffmpeg" if os.path.isfile(have)
               else "将回退到系统 PATH 里的 ffmpeg"))

    print("[6/6] 图标与工具脚本")
    shutil.copy2(os.path.join(INST, "mambo.ico"), os.path.join(PAYLOAD, "mambo.ico"))
    tools_dst = os.path.join(PAYLOAD, "tools")
    os.makedirs(tools_dst, exist_ok=True)
    for f in os.listdir(os.path.join(INST, "tools_src")):
        shutil.copy2(os.path.join(INST, "tools_src", f), os.path.join(tools_dst, f))

    # Windows cmd 解析批处理必须有 CRLF 换行，否则命令会被截断
    for base, _, files in os.walk(PAYLOAD):
        for f in files:
            if f.lower().endswith((".bat", ".cmd")):
                p = os.path.join(base, f)
                with open(p, "rb") as fh:
                    t = fh.read().decode("utf-8-sig").replace("\r\n", "\n")
                with open(p, "wb") as fh:
                    fh.write(t.replace("\n", "\r\n").encode("utf-8"))

    total = sum(os.path.getsize(os.path.join(b, f))
                for b, _, fs in os.walk(PAYLOAD) for f in fs)
    print("payload 完成：%.2f GB -> %s" % (total / 1024 ** 3, PAYLOAD))


if __name__ == "__main__":
    main()
