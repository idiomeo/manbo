# 曼波配音工作台（MamboVoice）

把文字、或者视频里的人声，一键换成「曼波」音色的本地小工具。
全程离线运行，不上传任何内容，也不产生任何费用。

- 引擎：GPT-SoVITS v2 + 曼波音色模型（CPU 推理）
- 语音识别：faster-whisper（CTranslate2）
- 界面：PySide6
- 音视频处理：ffmpeg

![文字转曼波](界面预览-文字转曼波.png)

![视频转曼波](界面预览-视频转曼波.png)

## 两个工作区

**文字转曼波**：输入文字 → 合成曼波语音，可调语速/语气，结果保存在 `output/`，带历史记录与播放器。

**视频转曼波**：拖入视频或音频 → 抽音轨 → 识别说话内容 → 逐句合成 → 按原时间轴对齐 → 封装回视频。
成品保存在源文件同目录，文件名后加 `-曼波`；也可点「打开输出目录」直接查看。

## 安装（普通用户）

1. 到 [Releases](https://github.com/idiomeo/manbo/releases) 把安装包 **所有文件** 下载到同一个文件夹：
   1 个 `MamboVoice-Setup-*.exe` + 若干 `*-N.bin` 分卷（约 600MB 一卷），缺一不可。
2. 双击 `MamboVoice-Setup-*.exe` 安装（无需管理员权限，默认装到 `%LOCALAPPDATA%\MamboVoice`）。
3. 安装完成后桌面会出现「曼波配音工作台」快捷方式，双击即可使用。

首次启动需要拉起语音引擎，约 20–40 秒，之后界面右上角显示「引擎在线」。

## 从源码运行（开发者）

```bat
:: 1) 准备 Python 3.10 环境并安装依赖
python -m venv venv
venv\Scripts\pip install -r requirements.txt

:: 2) 准备第三方资源（不入库，需自行放置到项目根目录）
::    GPT-SoVITS/          推理引擎源码与 pretrained_models/text
::    models/              曼波音色模型 manbo_e8_s168.pth、manbo-e10.ckpt
::    whisper-large/       或 whisper-small/，faster-whisper 模型目录
::    ffmpeg/bin/          可选，没有则使用系统 PATH 里的 ffmpeg

:: 3) 启动
曼波配音.bat
```

命令行合成：`命令行合成.bat 你好世界`
命令行视频转换：`视频转曼波.bat 视频.mp4`
若界面打不开，用 `排错启动.bat` 看控制台报错。

## 目录结构

```
gui.py             界面（两个工作区、播放器、引擎管理）
mambo.py           命令行文字合成
dub/video2mambo.py 视频转曼波流水线（可单独当命令行用）
dub/runtime.py     运行环境探测（解释器、自带 ffmpeg）
installer/         安装包脚本（Inno Setup）与 payload 组装
```

## 常见问题

**控制台出现 `[av1_mf] could not find any MFT...` / `[h264_mf] MFT name: ...`**
这不是报错。这几行来自 Qt 自带的 ffmpeg 后端：播放/加载媒体时它会向 Windows
Media Foundation 试探可用的硬件编码器。本项目的视频流程视频流是「直接复制」，
音频用 ffmpeg 内置 aac 编码器，都不经过 MFT，因此可以忽略。
从桌面快捷方式启动时没有控制台，也就看不到这些提示。

**合成很慢？** CPU 推理，一句约 1–8 秒。视频越长等待越久，进度见「处理记录」。

**识别不准？** 默认内置 `whisper-small`。把更精确的 `whisper-large` 模型目录
放进安装目录（与 `whisper-small` 同级），程序会优先使用它。

## 许可

本项目代码以 MIT 协议开源；GPT-SoVITS 及其预训练模型遵循其上游许可，
曼波音色模型仅供学习交流使用。
