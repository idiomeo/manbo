# -*- coding: utf-8 -*-
"""把安装包分卷上传到 GitHub Release。

用法：
    python installer/upload_release.py            # 上传 installer/output 下所有产物
    python installer/upload_release.py --tag v1.0.0

凭据取自 git credential（与 git push 相同），不会写入任何文件。
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "installer", "output")
OWNER, REPO = "idiomeo", "manbo"
TAG = "v1.0.0"

NOTE = """## 安装说明（Windows 10/11 x64）

1. 下载下面 **全部 3 个文件**，放在同一个文件夹里：
   - `MamboVoice-Setup-1.0.0.exe`
   - `MamboVoice-Setup-1.0.0-1.bin`
   - `MamboVoice-Setup-1.0.0-2.bin`
2. 双击 `MamboVoice-Setup-1.0.0.exe` 安装（无需管理员权限，装到 `%LOCALAPPDATA%\\MamboVoice`）。
3. 桌面出现「曼波配音工作台」快捷方式，双击即可使用。

安装包内已包含 Python 运行时、GPT-SoVITS 引擎、曼波音色模型、语音识别模型与 ffmpeg，
装完离线可用，首次启动拉引擎约 20–40 秒。

- 文字转曼波：输入文字 → 生成曼波语音，结果在 `output/`
- 视频转曼波：拖入视频 → 自动换成人声曼波，成品在源文件同目录（文件名后缀 `-曼波`），
  界面新增「打开输出目录」按钮可直接查看

> 关于控制台里的 `[av1_mf] could not find any MFT` / `[h264_mf] MFT name` 提示：
> 那是 Qt 自带 ffmpeg 后端在探测 Windows 硬件编码器，不是错误；本工具视频流是直接复制，
> 音频用内置 aac 编码器，不经过 MFT。从桌面快捷方式启动时没有控制台，看不到这些提示。
"""


def token():
    p = subprocess.run(
        ["git", "credential", "fill"], cwd=ROOT, capture_output=True, text=True,
        input="protocol=https\nhost=github.com\n\n")
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("拿不到 GitHub 凭据，请先 git push 一次或配置 PAT")


def api(url, tok, data=None, method=None, ctype="application/vnd.github+json"):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method or ("POST" if body else "GET"))
    req.add_header("Authorization", "Bearer " + tok)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def ensure_release(tok):
    rel = None
    try:
        rel = api("https://api.github.com/repos/%s/%s/releases/tags/%s" % (OWNER, REPO, TAG), tok)
        print("release 已存在:", rel["html_url"])
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    if rel is None:
        rel = api("https://api.github.com/repos/%s/%s/releases" % (OWNER, REPO), tok, {
            "tag_name": TAG,
            "name": "曼波配音工作台 %s" % TAG,
            "body": NOTE,
            "draft": False,
            "prerelease": False,
        })
        print("已创建 release:", rel["html_url"])
    return rel


def existing_assets(rel_id, tok):
    data = api("https://api.github.com/repos/%s/%s/releases/%d/assets" % (OWNER, REPO, rel_id), tok)
    return {a["name"]: a["size"] for a in data}


def upload(path, rel_id, tok, attempts=3):
    name = os.path.basename(path)
    size = os.path.getsize(path)
    for i in range(1, attempts + 1):
        print("  上传 %s（%.2f GB）第 %d 次…" % (name, size / 1024 ** 3, i))
        try:
            url = ("https://uploads.github.com/repos/%s/%s/releases/%d/assets?name=%s"
                   % (OWNER, REPO, rel_id, urllib.parse.quote(name)))
            req = urllib.request.Request(url, data=open(path, "rb"), method="POST")
            req.add_header("Authorization", "Bearer " + tok)
            req.add_header("Content-Type", "application/octet-stream")
            req.add_header("Content-Length", str(size))
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=7200) as r:
                res = json.loads(r.read())
            print("  完成 %s -> %s（%.0f 秒）" % (name, res["browser_download_url"], time.time() - t0))
            return True
        except Exception as e:
            print("  失败:", type(e).__name__, str(e)[:200])
            time.sleep(5 * i)
    return False


def main():
    tok = token()
    rel = ensure_release(tok)
    have = existing_assets(rel["id"], tok)
    files = sorted(f for f in os.listdir(OUT)
                   if f.endswith((".exe", ".bin")))
    if not files:
        raise SystemExit("installer/output 里没有产物，先编译安装包")
    ok = True
    for f in files:
        p = os.path.join(OUT, f)
        if have.get(f) == os.path.getsize(p):
            print("已存在，跳过:", f)
            continue
        ok = upload(p, rel["id"], tok) and ok
    print("全部完成" if ok else "有文件上传失败，请重试")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
