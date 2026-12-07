# -*- coding: utf-8 -*-
"""把安装包上传到 GitHub Release（可选工具；体积较大时也可自行传网盘）。

用法：
    python installer/upload_release.py           # 上传 installer/output 下所有产物
    python installer/upload_release.py --dry-run # 只列出待上传文件

凭据取自 git credential（与 git push 相同），只在内存里用，不落盘。
上传用 curl：urllib 在 GB 级长连接上容易在收尾阶段卡死，curl 稳定得多。
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dist")
if not os.path.isdir(OUT):
    OUT = os.path.join(ROOT, "installer", "output")
OWNER, REPO = "idiomeo", "manbo"
TAG = os.environ.get("MAMBO_TAG", "v1.0.1")

NOTE = """## 安装说明（Windows 10/11 x64）

1. 下载 `MamboVoice-Setup-1.0.1.exe`（单文件安装器）。
2. 双击安装（无需管理员权限，装到 `%LOCALAPPDATA%\\MamboVoice`）。
3. 桌面出现「曼波配音工作台」快捷方式，双击即可使用。

安装包内已包含 Python 运行时、GPT-SoVITS 引擎、曼波音色模型、语音识别模型与 ffmpeg，
模型权重按原始字节打包、未做任何压缩，装完离线可用，首次启动拉起引擎约 20–40 秒。

- 文字转曼波：输入文字 → 生成曼波语音，结果保存在 `output/`
- 视频转曼波：拖入视频 → 人声换成曼波，成品在源文件同目录（文件名后缀 `-曼波`），
  界面上的「打开输出目录」可直接定位

### 1.0.1 修复

- **修复「拖入 B 视频，出来的却是 A 视频的曼波音」**：分句缓存原先按「源文件所在文件夹」
  共享、按序号命名，同目录的另一个视频会直接命中上一个视频已合成的分句。
  现改为每个源文件独立缓存目录（按路径+大小+修改时间+语速+语气生成指纹），
  分句音频再按文本指纹命名，换视频、改识别结果、改语速都不会串音。
- 纯音频文件（mp3/wav 等）不再强行封装成 mp4，直接输出 m4a。
- 换源文件时清空「播放成品」指向，避免误播上一个视频的成品。
- 旧版遗留的共享缓存会在下次转换时自动清理。

> 控制台里的 `[av1_mf] could not find any MFT` / `[h264_mf] MFT name` 提示不是错误：
> 那是 Qt 自带 ffmpeg 后端在探测 Windows 硬件编码器。本工具视频流是直接复制，
> 音频用 ffmpeg 内置 aac 编码器，不经过 MFT；从桌面快捷方式启动时没有控制台，看不到这些提示。

源码与更新日志见 [仓库](https://github.com/idiomeo/manbo)。
"""


def token():
    p = subprocess.run(["git", "credential", "fill"], cwd=ROOT, capture_output=True,
                       text=True, input="protocol=https\nhost=github.com\n\n")
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("拿不到 GitHub 凭据：请先在本仓库 git push 一次，或配置 PAT")


def api(tok, url, data=None, method=None):
    cmd = ["curl", "-sS", "-H", "Authorization: Bearer " + tok,
           "-H", "Accept: application/vnd.github+json",
           "-H", "Content-Type: application/json"]
    if data is not None:
        cmd += ["-X", method or "POST", "-d", json.dumps(data)]
    elif method:
        cmd += ["-X", method]
    cmd.append(url)
    out = subprocess.run(cmd, capture_output=True, text=True)
    try:
        return json.loads(out.stdout or "{}")
    except json.JSONDecodeError:
        raise SystemExit("接口返回异常: " + out.stdout[:300] + out.stderr[:300])


def ensure_release(tok):
    rel = api(tok, "https://api.github.com/repos/%s/%s/releases/tags/%s" % (OWNER, REPO, TAG))
    if rel.get("id"):
        print("release 已存在:", rel["html_url"])
        return rel
    rel = api(tok, "https://api.github.com/repos/%s/%s/releases" % (OWNER, REPO), {
        "tag_name": TAG,
        "name": "曼波配音工作台 " + TAG,
        "body": NOTE,
        "draft": False,
        "prerelease": False,
    })
    print("已创建 release:", rel["html_url"])
    return rel


def assets(tok, rel_id):
    data = api(tok, "https://api.github.com/repos/%s/%s/releases/%d/assets"
               % (OWNER, REPO, rel_id))
    return {a["name"]: a for a in (data if isinstance(data, list) else [])}


def upload(tok, rel_id, path, attempts=3):
    name = os.path.basename(path)
    size = os.path.getsize(path)
    for i in range(1, attempts + 1):
        print("  上传 %s（%.2f GB）第 %d 次…" % (name, size / 1024 ** 3, i), flush=True)
        t0 = time.time()
        p = subprocess.run([
            "curl", "-sS", "-X", "POST",
            "-H", "Authorization: Bearer " + tok,
            "-H", "Content-Type: application/octet-stream",
            "--upload-file", path, "--max-time", "5400",
            "-w", "%{http_code}",
            "https://uploads.github.com/repos/%s/%s/releases/%d/assets?name=%s"
            % (OWNER, REPO, rel_id, name)], capture_output=True, text=True)
        code = (p.stdout or "").strip()[-3:]
        if code == "201":
            print("  完成 %s（%.0f 秒）" % (name, time.time() - t0), flush=True)
            return True
        stale = assets(tok, rel_id).get(name)
        if stale and stale.get("state") != "uploaded":
            api(tok, "https://api.github.com/repos/%s/%s/releases/assets/%d"
                % (OWNER, REPO, stale["id"]), method="DELETE")
        print("  失败 http=%s %s" % (code, p.stderr[:160]), flush=True)
        time.sleep(5 * i)
    return False


def main():
    dry = "--dry-run" in sys.argv
    tok = token()
    rel = ensure_release(tok)
    have = assets(tok, rel["id"])
    files = sorted(f for f in os.listdir(OUT) if f.endswith((".exe", ".bin")))
    if not files:
        raise SystemExit("installer/output 里没有产物，先编译安装包")
    ok = True
    for f in files:
        p = os.path.join(OUT, f)
        cur = have.get(f)
        if cur and cur.get("state") == "uploaded" and cur.get("size") == os.path.getsize(p):
            print("已存在，跳过:", f)
            continue
        if dry:
            print("待上传:", f, "%.2f GB" % (os.path.getsize(p) / 1024 ** 3))
            continue
        ok = upload(tok, rel["id"], p) and ok
    print("全部完成" if ok else "有文件上传失败，请重试")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
