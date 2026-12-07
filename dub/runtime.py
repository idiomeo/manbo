# -*- coding: utf-8 -*-
"""运行环境探测：定位 Python 解释器与 ffmpeg，兼容源码运行和安装包运行。

源码运行：   <项目>\\venv\\Scripts\\python.exe
安装包运行： <安装目录>\\python\\python.exe
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FFMPEG_BIN = os.path.join(ROOT, "ffmpeg", "bin")


def python_exe():
    """返回用来跑 GPT-SoVITS api.py 的解释器路径。"""
    for rel in (("python", "python.exe"), ("venv", "Scripts", "python.exe")):
        p = os.path.join(ROOT, *rel)
        if os.path.isfile(p):
            return p
    return os.path.join(ROOT, "python", "python.exe")


def child_env():
    """子进程环境：把自带的 ffmpeg 目录放到 PATH 最前面。"""
    env = os.environ.copy()
    if os.path.isdir(FFMPEG_BIN):
        env["PATH"] = FFMPEG_BIN + os.pathsep + env.get("PATH", "")
    return env
