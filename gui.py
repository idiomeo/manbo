# -*- coding: utf-8 -*-
"""曼波配音工作台 - 本地图形界面

两个工作区：
  · 文字转曼波：输入文字，直接合成曼波语音
  · 视频转曼波：导入视频/音频，识别其中人声，用曼波音色重新配音并封装回视频

双击「曼波配音.bat」启动；引擎（GPT-SoVITS v2 + 曼波音色）由界面自动管理。
"""
import json
import os
import subprocess
import sys
import time
import traceback
import urllib.request

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal, QSize
from PySide6.QtGui import QFont, QKeySequence, QShortcut, QColor, QPainter, QPen, QTextCursor
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar, QPushButton,
    QSlider, QTabWidget, QVBoxLayout, QWidget, QMessageBox,
)

ROOT = os.path.dirname(os.path.abspath(__file__))
DUB_DIR = os.path.join(ROOT, "dub")
API = "http://127.0.0.1:9880"
OUT_DIR = os.path.join(ROOT, "output")
REF_WAV = os.path.join(ROOT, "GPT-SoVITS", "refer.wav")
REF_TEXT = "大家好，欢迎来到我的频道，今天给大家分享一个有趣的内容。"
LOG_PATH = os.path.join(ROOT, "gui.log")

if DUB_DIR not in sys.path:
    sys.path.insert(0, DUB_DIR)

from runtime import child_env, python_exe  # noqa: E402  （dub/runtime.py）

VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".flv", ".webm", ".m4v", ".ts", ".wmv")
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg")

APP_QSS = """
QWidget#root { background: #f4f5f7; }
QFrame#card { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 14px; }
QFrame#soft { background: #fafbfd; border: 1px solid #eceef2; border-radius: 12px; }
QLabel#title { font-size: 21px; font-weight: 700; color: #111827; }
QLabel#subtitle { font-size: 12px; color: #8b909a; }
QLabel#section { font-size: 13px; font-weight: 600; color: #374151; }
QLabel#hint { font-size: 12px; color: #9aa0aa; }
QLabel#value { font-size: 12px; color: #4f6ef7; font-weight: 600; }
QLabel#time { font-size: 12px; color: #8b909a; }
QLabel#file { font-size: 12px; color: #3346c9; background: #eef1fe; border-radius: 8px;
              padding: 4px 10px; }
QPlainTextEdit { border: 1px solid #eceef2; border-radius: 10px; background: #fafbfd;
                 color: #1f2329; padding: 10px; }
QPlainTextEdit:focus { border: 1px solid #c9d2fb; background: #ffffff; }
QPushButton#primary { background: #4f6ef7; color: #ffffff; border: none; border-radius: 10px;
                      padding: 11px 26px; font-size: 14px; font-weight: 600; }
QPushButton#primary:hover { background: #4461e2; }
QPushButton#primary:pressed { background: #3a54c8; }
QPushButton#primary:disabled { background: #c3cbf1; color: #ffffff; }
QPushButton#ghost { background: #ffffff; color: #374151; border: 1px solid #e0e3e8;
                    border-radius: 10px; padding: 9px 14px; font-size: 13px; }
QPushButton#ghost:hover { background: #f3f4f7; }
QPushButton#ghost:disabled { color: #b9bec7; background: #fafbfc; }
QPushButton#play { background: #eef1fe; color: #4f6ef7; border: none; border-radius: 18px;
                   font-size: 15px; font-weight: 700; }
QPushButton#play:hover { background: #e2e7fd; }
QPushButton#play:disabled { background: #f3f4f7; color: #c3c8d0; }
QListWidget { border: none; background: transparent; font-size: 13px; }
QListWidget::item { padding: 9px 10px; border-radius: 9px; color: #3d4350; }
QListWidget::item:hover { background: #f5f6f9; }
QListWidget::item:selected { background: #eef1fe; color: #3346c9; }
QSlider::groove:horizontal { height: 4px; background: #e8eaee; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #4f6ef7; border-radius: 2px; }
QSlider::handle:horizontal { width: 15px; height: 15px; margin: -6px 0; border-radius: 8px;
                             background: #ffffff; border: 2px solid #4f6ef7; }
QCheckBox { font-size: 12px; color: #6b7280; spacing: 6px; }
QTabWidget#tabs::pane { border: none; margin-top: 10px; }
QTabBar::tab { background: transparent; color: #7b8190; padding: 7px 20px;
               margin-right: 6px; border-radius: 9px; font-size: 13px; font-weight: 600; }
QTabBar::tab:hover { color: #374151; background: #e9ebf0; }
QTabBar::tab:selected { background: #ffffff; color: #3346c9; }
QProgressBar { background: #eef0f4; border: none; border-radius: 6px; height: 12px;
               text-align: center; font-size: 11px; color: #6b7280; }
QProgressBar::chunk { background: #4f6ef7; border-radius: 6px; }
"""


def log_exc(exc_type, exc, tb):
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(time.strftime("[%Y-%m-%d %H:%M:%S]\n"))
        traceback.print_exception(exc_type, exc, tb, file=f)
    sys.__excepthook__(exc_type, exc, tb)


class Engine:
    """管理后台 GPT-SoVITS 推理服务"""

    def __init__(self):
        self.proc = None

    @staticmethod
    def online():
        try:
            urllib.request.urlopen(API + "/docs", timeout=2)
            return True
        except Exception:
            return False

    def start(self):
        if self.online():
            return True
        py = python_exe()
        args = [
            py, "api.py", "-a", "127.0.0.1", "-p", "9880", "-d", "cpu", "-fp",
            "-s", os.path.join(ROOT, "models", "manbo_e8_s168.pth"),
            "-g", os.path.join(ROOT, "models", "manbo-e10.ckpt"),
            "-dr", REF_WAV, "-dl", "zh",
        ]
        logf = open(os.path.join(ROOT, "api.log"), "a", encoding="utf-8", errors="ignore")
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
        self.proc = subprocess.Popen(
            args, cwd=os.path.join(ROOT, "GPT-SoVITS"),
            stdout=logf, stderr=subprocess.STDOUT, creationflags=flags,
            env=child_env(),
        )
        return False

    @staticmethod
    def stop():
        killed = False
        try:
            import psutil
            for conn in psutil.net_connections(kind="inet"):
                if conn.laddr and conn.laddr.port == 9880 and conn.status == psutil.CONN_LISTEN:
                    try:
                        psutil.Process(conn.pid).kill()
                        killed = True
                    except Exception:
                        pass
        except Exception:
            pass
        return killed


class EngineStarter(QThread):
    finished_ok = Signal(bool)

    def __init__(self, engine):
        super().__init__()
        self.engine = engine

    def run(self):
        self.engine.start()
        for _ in range(180):
            if self.engine.online():
                self.finished_ok.emit(True)
                return
            time.sleep(1)
        self.finished_ok.emit(False)


class SynthWorker(QThread):
    done = Signal(str)
    fail = Signal(str)

    def __init__(self, text, speed, temperature):
        super().__init__()
        self.text = text
        self.speed = speed
        self.temperature = temperature

    def run(self):
        payload = {
            "text": self.text,
            "text_language": "zh",
            "refer_wav_path": REF_WAV,
            "prompt_text": REF_TEXT,
            "prompt_language": "zh",
            "top_k": 15,
            "top_p": 0.9,
            "temperature": self.temperature,
            "speed": self.speed,
        }
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(
                API + "/", data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as resp:
                audio = resp.read()
            os.makedirs(OUT_DIR, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = os.path.join(OUT_DIR, stamp + ".wav")
            with open(path, "wb") as f:
                f.write(audio)
            with open(os.path.join(OUT_DIR, stamp + ".txt"), "w", encoding="utf-8") as f:
                f.write(self.text)
            self.done.emit(path)
        except Exception as exc:
            msg = str(exc)
            if "IncompleteRead" in msg:
                msg = ("引擎返回了空结果。常见原因：文本里含有暂不支持的字符（如日文、韩文），"
                       "或引擎进程刚异常退出。可先删掉特殊字符重试；仍失败请查看 api.log。")
            self.fail.emit(msg)


class DubWorker(QThread):
    """视频转曼波：在后台线程跑完整流水线"""

    progress = Signal(int, str)
    done = Signal(dict)
    fail = Signal(str)
    cancelled = Signal()

    def __init__(self, video, out, speed, temperature):
        super().__init__()
        self.video = video
        self.out = out
        self.speed = speed
        self.temperature = temperature
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            if DUB_DIR not in sys.path:
                sys.path.insert(0, DUB_DIR)
            from video2mambo import convert, Cancelled
            try:
                res = convert(
                    self.video, self.out, self.speed, self.temperature,
                    progress=lambda p, m: self.progress.emit(p, m),
                    cancel=lambda: self._stop,
                )
                self.done.emit(res)
            except Cancelled:
                self.cancelled.emit()
        except Exception as exc:
            self.fail.emit(str(exc))


class StatusPill(QLabel):
    def __init__(self):
        super().__init__("●  检测中")
        self.setAlignment(Qt.AlignCenter)
        self.state = "idle"
        self.set_state("idle")

    def set_state(self, state):
        self.state = state
        text, dot, fg, bg = {
            "online": ("●  引擎在线", "#12b76a", "#0a7f4c", "#e9f9f0"),
            "offline": ("●  引擎离线", "#f04438", "#b42318", "#fdecea"),
            "starting": ("●  启动中…", "#f79009", "#a15c00", "#fff5e6"),
            "busy": ("●  合成中…", "#4f6ef7", "#3346c9", "#eef1fe"),
            "idle": ("●  检测中", "#98a2b3", "#667085", "#f2f4f7"),
        }[state]
        self.setText(text)
        self.setStyleSheet(
            f"color:{fg}; background:{bg}; border-radius:11px; padding:5px 12px; font-size:12px;")


class DropArea(QFrame):
    """虚线拖放区，支持拖入文件或点击选择"""

    picked = Signal(str)
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(96)
        self.hover = False
        self.title = "把视频拖到这里"
        self.sub = "或点击选择文件 · 支持 mp4 / mov / mkv / 音频"

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(3)
        lay.addStretch(1)
        self.lab1 = QLabel(self.title)
        self.lab1.setAlignment(Qt.AlignCenter)
        self.lab1.setStyleSheet("font-size:14px; font-weight:600; color:#4a5160;")
        self.lab2 = QLabel(self.sub)
        self.lab2.setAlignment(Qt.AlignCenter)
        self.lab2.setStyleSheet("font-size:12px; color:#9aa0aa;")
        lay.addWidget(self.lab1)
        lay.addWidget(self.lab2)
        lay.addStretch(1)

    def set_file(self, path):
        if path:
            self.lab1.setText(os.path.basename(path))
            self.lab1.setStyleSheet("font-size:14px; font-weight:600; color:#3346c9;")
            self.lab2.setText("已选择 · 重新拖入可替换")
        else:
            self.lab1.setText(self.title)
            self.lab1.setStyleSheet("font-size:14px; font-weight:600; color:#4a5160;")
            self.lab2.setText(self.sub)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        p.setBrush(QColor("#f2f5ff" if self.hover else "#fafbfd"))
        pen = QPen(QColor("#9fb0f5" if self.hover else "#d3d8e2"), 1.6, Qt.DashLine)
        p.setPen(pen)
        p.drawRoundedRect(rect, 12, 12)

    def _urls(self, e):
        if e.mimeData().hasUrls():
            for u in e.mimeData().urls():
                if u.isLocalFile():
                    return u.toLocalFile()
        return None

    def dragEnterEvent(self, e):
        if self._urls(e):
            self.hover = True
            self.update()
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.hover = False
        self.update()

    def dropEvent(self, e):
        path = self._urls(e)
        self.hover = False
        self.update()
        if path:
            self.picked.emit(path)

    def mousePressEvent(self, e):
        self.clicked.emit()


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("曼波配音工作台")
        self.resize(1040, 720)
        self.setMinimumSize(900, 620)
        self.engine = Engine()
        self.worker = None
        self.starter = None
        self.dub = None
        self.current_path = None
        self.video_path = None
        self.video_dur = 0.0
        self.out_path = None

        self.audio_out = QAudioOutput()
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_out)
        self.player.positionChanged.connect(self.on_pos)
        self.player.durationChanged.connect(self.on_dur)
        self.player.playbackStateChanged.connect(self.on_state)

        self.build_ui()
        self.refresh_history()
        QTimer.singleShot(150, self.ensure_engine)
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.poll_engine)
        self.status_timer.start(6000)

    def busy(self):
        return bool((self.worker and self.worker.isRunning()) or
                    (self.dub and self.dub.isRunning()))

    def poll_engine(self):
        if self.busy():
            return
        if self.starter and self.starter.isRunning():
            return
        alive = Engine.online()
        if alive and self.pill.state != "online":
            self.pill.set_state("online")
        elif not alive and self.pill.state == "online":
            self.pill.set_state("offline")
            self.lbl_msg.setText("引擎已断开，点「生成配音」会自动重新启动")

    # ---------- UI ----------
    def build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("曼波配音工作台")
        title.setObjectName("title")
        subtitle = QLabel("本地离线 · 全部免费 · GPT-SoVITS v2 曼波音色")
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.pill = StatusPill()
        header.addWidget(self.pill)
        self.btn_stop_engine = QPushButton("停止引擎")
        self.btn_stop_engine.setObjectName("ghost")
        self.btn_stop_engine.clicked.connect(self.on_stop_engine)
        header.addWidget(self.btn_stop_engine)
        root.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("tabs")
        self.tabs.addTab(self.build_text_page(), "文字转曼波")
        self.tabs.addTab(self.build_video_page(), "视频转曼波")
        root.addWidget(self.tabs, 1)

        root.addWidget(self.build_player_bar())
        self.refresh_shortcuts()

    def refresh_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+Return"), self, self.on_generate)
        QShortcut(QKeySequence("Ctrl+Enter"), self, self.on_generate)

    # ---- 文字页 ----
    def build_text_page(self):
        page = QWidget()
        body = QHBoxLayout(page)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)

        left = QFrame()
        left.setObjectName("card")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(18, 16, 18, 16)
        lv.setSpacing(10)

        lab1 = QLabel("配音文本")
        lab1.setObjectName("section")
        lv.addWidget(lab1)

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("在这里输入要读的文字…\n支持逗号、句号、换行做自然停顿。")
        self.editor.setFont(QFont("Microsoft YaHei UI", 12))
        self.editor.setMinimumHeight(170)
        lv.addWidget(self.editor, 1)

        self.sl_speed, self.speed_val = self.make_slider_row(
            lv, "语速", 50, 150, 100, lambda v: f"{v/100:.2f}x")
        self.sl_temp, self.temp_val = self.make_slider_row(
            lv, "语气", 40, 120, 90, lambda v: f"{v/100:.2f}")

        hint = QLabel("语气越低越平稳，越高越有起伏；调完重新点“生成”即可")
        hint.setObjectName("hint")
        lv.addWidget(hint)

        bottom = QHBoxLayout()
        self.lbl_msg = QLabel("")
        self.lbl_msg.setObjectName("hint")
        bottom.addWidget(self.lbl_msg, 1)
        self.btn_gen = QPushButton("生成配音")
        self.btn_gen.setObjectName("primary")
        self.btn_gen.clicked.connect(self.on_generate)
        bottom.addWidget(self.btn_gen)
        lv.addLayout(bottom)
        body.addWidget(left, 3)

        right = QFrame()
        right.setObjectName("card")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(16, 16, 16, 16)
        rv.setSpacing(8)
        lab2 = QLabel("历史记录")
        lab2.setObjectName("section")
        rv.addWidget(lab2)
        self.listw = QListWidget()
        self.listw.itemDoubleClicked.connect(self.on_pick)
        self.listw.itemClicked.connect(self.on_pick)
        rv.addWidget(self.listw, 1)
        self.btn_open = QPushButton("打开输出文件夹")
        self.btn_open.setObjectName("ghost")
        self.btn_open.clicked.connect(lambda: os.startfile(OUT_DIR))
        rv.addWidget(self.btn_open)
        body.addWidget(right, 2)
        return page

    def make_slider_row(self, layout, label, lo, hi, val, fmt):
        row = QHBoxLayout()
        lab = QLabel(label)
        lab.setObjectName("section")
        lab.setFixedWidth(42)
        value = QLabel(fmt(val))
        value.setObjectName("value")
        value.setFixedWidth(50)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sl = QSlider(Qt.Horizontal)
        sl.setRange(lo, hi)
        sl.setValue(val)
        sl.valueChanged.connect(lambda v: value.setText(fmt(v)))
        row.addWidget(lab)
        row.addWidget(sl, 1)
        row.addWidget(value)
        layout.addLayout(row)
        return sl, value

    # ---- 视频页 ----
    def build_video_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        card = QFrame()
        card.setObjectName("card")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(18, 16, 18, 16)
        cv.setSpacing(10)

        lab = QLabel("源文件")
        lab.setObjectName("section")
        cv.addWidget(lab)

        self.drop = DropArea()
        self.drop.picked.connect(self.set_video)
        self.drop.clicked.connect(self.pick_video)
        cv.addWidget(self.drop)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_choose = QPushButton("选择文件…")
        self.btn_choose.setObjectName("ghost")
        self.btn_choose.clicked.connect(self.pick_video)
        row.addStretch(1)
        row.addWidget(self.btn_choose)
        cv.addLayout(row)

        self.sl_vspeed, self.vspeed_val = self.make_slider_row(
            cv, "语速", 50, 150, 100, lambda v: f"{v/100:.2f}x")
        self.sl_vtemp, self.vtemp_val = self.make_slider_row(
            cv, "语气", 40, 120, 90, lambda v: f"{v/100:.2f}")

        self.prog = QProgressBar()
        self.prog.setRange(0, 100)
        self.prog.setValue(0)
        self.prog.setTextVisible(False)
        self.prog.hide()
        cv.addWidget(self.prog)

        self.lbl_vmsg = QLabel("选择视频后开始转换，全程本地处理，不上传任何内容")
        self.lbl_vmsg.setObjectName("hint")
        cv.addWidget(self.lbl_vmsg)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.btn_convert = QPushButton("开始转换")
        self.btn_convert.setObjectName("primary")
        self.btn_convert.clicked.connect(self.on_convert)
        btns.addWidget(self.btn_convert)
        self.btn_cancel = QPushButton("停止")
        self.btn_cancel.setObjectName("ghost")
        self.btn_cancel.hide()
        self.btn_cancel.clicked.connect(self.on_cancel_dub)
        btns.addWidget(self.btn_cancel)
        btns.addStretch(1)
        self.btn_play_out = QPushButton("播放成品")
        self.btn_play_out.setObjectName("ghost")
        self.btn_play_out.setEnabled(False)
        self.btn_play_out.clicked.connect(self.on_play_out)
        btns.addWidget(self.btn_play_out)
        self.btn_outdir = QPushButton("打开输出目录")
        self.btn_outdir.setObjectName("ghost")
        self.btn_outdir.setToolTip("打开成品所在文件夹；未转换时打开源文件所在文件夹")
        self.btn_outdir.clicked.connect(self.on_open_outdir)
        btns.addWidget(self.btn_outdir)
        cv.addLayout(btns)

        tip = QLabel("转好的文件保存在源文件同目录，文件名后加「-曼波」。"
                     "原视频若带背景音乐会被一并替换；带口型出镜的画面会出现轻微不同步。")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        cv.addWidget(tip)

        outer.addWidget(card)

        log_card = QFrame()
        log_card.setObjectName("card")
        lgv = QVBoxLayout(log_card)
        lgv.setContentsMargins(18, 14, 18, 14)
        lgv.setSpacing(8)
        head = QHBoxLayout()
        lab2 = QLabel("处理记录")
        lab2.setObjectName("section")
        head.addWidget(lab2)
        head.addStretch(1)
        self.btn_clear_log = QPushButton("清空")
        self.btn_clear_log.setObjectName("ghost")
        self.btn_clear_log.clicked.connect(lambda: self.vlog.clear())
        head.addWidget(self.btn_clear_log)
        lgv.addLayout(head)

        self.vlog = QPlainTextEdit()
        self.vlog.setReadOnly(True)
        self.vlog.setMinimumHeight(112)
        self.vlog.setFont(QFont("Microsoft YaHei UI", 9))
        self.vlog.setPlaceholderText(
            "这里会逐条显示：抽轨 → 识别人声 → 逐句合成 → 封装视频的进度。")
        lgv.addWidget(self.vlog, 1)
        outer.addWidget(log_card, 1)
        return page

    # ---------- 引擎 ----------
    def ensure_engine(self):
        if self.engine.online():
            self.pill.set_state("online")
            self.btn_gen.setEnabled(True)
            return
        self.pill.set_state("starting")
        self.btn_gen.setEnabled(False)
        self.lbl_msg.setText("正在启动语音引擎，首次约 40 秒…")
        self.starter = EngineStarter(self.engine)
        self.starter.finished_ok.connect(self.on_engine_ready)
        self.starter.start()

    def on_engine_ready(self, ok):
        if ok:
            self.pill.set_state("online")
            self.btn_gen.setEnabled(True)
            self.lbl_msg.setText("引擎就绪，可以开始配音了")
        else:
            self.pill.set_state("offline")
            self.btn_gen.setEnabled(False)
            self.lbl_msg.setText("引擎启动失败，请查看 api.log")

    def on_stop_engine(self):
        if self.busy():
            QMessageBox.information(self, "正在处理", "当前还有任务在跑，等它结束再停止引擎。")
            return
        if Engine.stop():
            self.engine.proc = None
            self.pill.set_state("offline")
            self.btn_gen.setEnabled(False)
            self.lbl_msg.setText("引擎已停止，再点一次「生成配音」会自动重启")
        else:
            self.lbl_msg.setText("没有检测到正在运行的引擎")

    # ---------- 文字合成 ----------
    def on_generate(self):
        if self.busy():
            return
        text = self.editor.toPlainText().strip()
        if not text:
            self.lbl_msg.setText("请先输入要读的文字")
            self.editor.setFocus()
            return
        if not Engine.online():
            self.ensure_engine()
            self.lbl_msg.setText("引擎还没就绪，稍等一下再点生成")
            return

        self.btn_gen.setEnabled(False)
        self.btn_gen.setText("合成中…")
        self.pill.set_state("busy")
        self.lbl_msg.setText("正在合成，CPU 推理约 3–15 秒…")
        speed = self.sl_speed.value() / 100.0
        temp = self.sl_temp.value() / 100.0
        self.worker = SynthWorker(text, speed, temp)
        self.worker.done.connect(self.on_done)
        self.worker.fail.connect(self.on_fail)
        self.worker.start()

    def on_done(self, path):
        self.btn_gen.setEnabled(True)
        self.btn_gen.setText("生成配音")
        self.pill.set_state("online")
        self.lbl_msg.setText("已完成：" + os.path.basename(path))
        self.load_audio(path)
        self.refresh_history()
        if self.chk_auto.isChecked():
            self.player.play()

    def on_fail(self, msg):
        self.btn_gen.setEnabled(True)
        self.btn_gen.setText("生成配音")
        self.pill.set_state("online")
        self.lbl_msg.setText("合成失败：" + msg[:80])
        QMessageBox.warning(self, "合成失败", msg[:400])

    # ---------- 视频转换 ----------
    def pick_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择视频或音频", "",
            "视频文件 (*.mp4 *.mov *.mkv *.avi *.flv *.webm *.m4v *.ts);;"
            "音频文件 (*.wav *.mp3 *.m4a *.aac *.flac);;所有文件 (*.*)")
        if path:
            self.set_video(path)

    def set_video(self, path):
        if not os.path.exists(path):
            self.lbl_vmsg.setText("找不到文件：" + path)
            return
        ext = os.path.splitext(path)[1].lower()
        if ext not in VIDEO_EXTS + AUDIO_EXTS:
            self.lbl_vmsg.setText("这个格式可能不支持，建议用 mp4 / mov / mkv / wav")
        self.video_path = path
        self.drop.set_file(path)
        self.btn_convert.setEnabled(True)
        # 换了源文件，上一支视频的成品就不能再算“当前成品”，否则容易误以为新文件没转换成功
        self.out_path = None
        self.btn_play_out.setEnabled(False)
        self.video_dur = 0.0
        try:
            from video2mambo import probe
            dur, w, h = probe(path)
            self.video_dur = dur
            size = f"{w}×{h} · " if w else ""
            self.lbl_vmsg.setText(
                "%s%s · 时长 %d:%02d · 预计处理 %d 分钟左右"
                % (size, ext.upper().lstrip("."), int(dur // 60), int(dur % 60),
                   max(1, int(dur / 40) + 1)))
        except Exception:
            self.lbl_vmsg.setText("已选择文件，点击「开始转换」")
        self.prog.hide()

    def vlog_add(self, msg):
        if os.environ.get("MAMBO_DEBUG"):
            print("[VLOG]", msg, file=sys.stderr, flush=True)
        stamp = time.strftime("%H:%M:%S")
        if not hasattr(self, "_vlog_lines"):
            self._vlog_lines = []
        self._vlog_lines.append("[%s] %s" % (stamp, msg))
        self._vlog_lines = self._vlog_lines[-200:]
        self.vlog.setPlainText(chr(10).join(self._vlog_lines))
        self.vlog.moveCursor(QTextCursor.End)

    def on_convert(self):
        if self.busy():
            return
        if not self.video_path:
            self.pick_video()
            return
        if not Engine.online():
            self.lbl_vmsg.setText("正在启动语音引擎，请稍候…")
            self.ensure_engine()
            return

        stem, _ = os.path.splitext(self.video_path)
        out = stem + "-曼波.mp4"
        self.out_path = out
        self.prog.show()
        self.prog.setValue(0)
        self.btn_convert.setEnabled(False)
        self.btn_convert.setText("转换中…")
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.setText("停止")
        self.btn_cancel.show()
        self.btn_play_out.setEnabled(False)
        self.pill.set_state("busy")
        self._last_vmsg = ""
        self.vlog_add("开始处理 %s" % os.path.basename(self.video_path))

        self.dub = DubWorker(self.video_path, out,
                             self.sl_vspeed.value() / 100.0,
                             self.sl_vtemp.value() / 100.0)
        self.dub.progress.connect(self.on_dub_progress)
        self.dub.done.connect(self.on_dub_done)
        self.dub.fail.connect(self.on_dub_fail)
        self.dub.cancelled.connect(self.on_dub_cancelled)
        self.dub.start()

    def on_dub_progress(self, pct, msg):
        self.prog.setValue(pct)
        self.lbl_vmsg.setText(msg)
        if msg != getattr(self, "_last_vmsg", ""):
            self._last_vmsg = msg
            self.vlog_add(msg)

    def on_dub_done(self, res):
        self.btn_convert.setEnabled(True)
        self.btn_convert.setText("开始转换")
        self.btn_cancel.hide()
        self.pill.set_state("online")
        self.prog.setValue(100)
        self.prog.hide()
        self.out_path = res["out"]
        self.btn_play_out.setEnabled(True)
        self.lbl_vmsg.setText(
            "完成 · %d 句全部转成曼波 · 用时 %d 秒 · %s"
            % (res["ok"], int(res["elapsed"]), os.path.basename(res["out"])))
        self.vlog_add("完成：%d 句，输出 %s（%.1fMB）"
                      % (res["ok"], os.path.basename(res["out"]),
                         os.path.getsize(res["out"]) / 1048576))
        self.load_audio(res["out"])
        if self.chk_auto.isChecked():
            self.player.play()

    def on_dub_fail(self, msg):
        self.btn_convert.setEnabled(True)
        self.btn_convert.setText("开始转换")
        self.btn_cancel.hide()
        self.prog.hide()
        self.pill.set_state("online")
        self.lbl_vmsg.setText("转换失败：" + msg[:90])
        self.vlog_add("失败：" + msg[:200])
        QMessageBox.warning(self, "转换失败", msg[:400])

    def on_dub_cancelled(self):
        self.btn_convert.setEnabled(True)
        self.btn_convert.setText("开始转换")
        self.btn_cancel.hide()
        self.prog.hide()
        self.pill.set_state("online")
        self.lbl_vmsg.setText("已停止。已生成的分句缓存在源文件旁的 mambo_tmp（每个源文件独立目录），下次会复用。")
        self.vlog_add("已手动停止")

    def on_cancel_dub(self):
        if self.dub and self.dub.isRunning():
            self.dub.stop()
            self.btn_cancel.setEnabled(False)
            self.btn_cancel.setText("停止中…")

    def on_play_out(self):
        if self.out_path and os.path.exists(self.out_path):
            os.startfile(self.out_path)

    def on_open_outdir(self):
        """成品所在目录 -> 源文件目录 -> 默认输出目录，逐级回退。"""
        target = None
        if self.out_path and os.path.exists(self.out_path):
            target = os.path.dirname(self.out_path)
        elif self.video_path and os.path.exists(self.video_path):
            target = os.path.dirname(self.video_path)
        if not target or not os.path.isdir(target):
            target = OUT_DIR
            os.makedirs(target, exist_ok=True)
        os.startfile(target)

    # ---------- 播放 ----------
    def build_player_bar(self):
        bar = QFrame()
        bar.setObjectName("card")
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(16, 12, 16, 12)
        bh.setSpacing(12)
        self.btn_play = QPushButton("▶")
        self.btn_play.setObjectName("play")
        self.btn_play.setFixedSize(36, 36)
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self.toggle_play)
        bh.addWidget(self.btn_play)

        self.lbl_time = QLabel("00:00 / 00:00")
        self.lbl_time.setObjectName("time")
        bh.addWidget(self.lbl_time)

        self.sl_pos = QSlider(Qt.Horizontal)
        self.sl_pos.setRange(0, 0)
        self.sl_pos.sliderMoved.connect(self.player.setPosition)
        bh.addWidget(self.sl_pos, 1)

        self.chk_auto = QCheckBox("生成后自动播放")
        self.chk_auto.setChecked(True)
        bh.addWidget(self.chk_auto)

        self.btn_save = QPushButton("另存为…")
        self.btn_save.setObjectName("ghost")
        self.btn_save.setEnabled(False)
        self.btn_save.clicked.connect(self.on_save)
        bh.addWidget(self.btn_save)
        return bar

    def load_audio(self, path):
        self.current_path = path
        self.player.setSource(QUrl.fromLocalFile(path))
        self.btn_play.setEnabled(True)
        self.btn_save.setEnabled(True)

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            return
        if self.player.source().isEmpty():
            return
        if self.player.position() >= self.player.duration() - 60:
            self.player.setPosition(0)
        self.player.play()

    def on_pos(self, pos):
        if not self.sl_pos.isSliderDown():
            self.sl_pos.setValue(pos)
        self.lbl_time.setText(
            f"{self.fmt(pos)} / {self.fmt(self.player.duration())}")

    def on_dur(self, dur):
        self.sl_pos.setRange(0, dur)

    def on_state(self, state):
        self.btn_play.setText("❚❚" if state == QMediaPlayer.PlayingState else "▶")

    @staticmethod
    def fmt(ms):
        ms = max(0, ms)
        return f"{ms//60000:02d}:{(ms//1000)%60:02d}"

    # ---------- 历史 ----------
    def refresh_history(self):
        self.listw.clear()
        if not os.path.isdir(OUT_DIR):
            return
        files = [os.path.join(OUT_DIR, f) for f in os.listdir(OUT_DIR) if f.endswith(".wav")]
        files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for p in files[:60]:
            txt = ""
            side = p[:-4] + ".txt"
            if os.path.exists(side):
                try:
                    txt = open(side, encoding="utf-8").read().strip()
                except Exception:
                    txt = ""
            label = txt[:26] + ("…" if len(txt) > 26 else "")
            stamp = time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(p)))
            item = QListWidgetItem(f"{stamp}   {label or os.path.basename(p)}")
            item.setData(Qt.UserRole, p)
            item.setSizeHint(QSize(0, 34))
            self.listw.addItem(item)

    def on_pick(self, item):
        path = item.data(Qt.UserRole)
        if path and os.path.exists(path):
            self.load_audio(path)
            self.player.play()

    def on_save(self):
        if not self.current_path or not os.path.exists(self.current_path):
            return
        ext = os.path.splitext(self.current_path)[1].lower()
        if ext in (".mp4", ".m4a"):
            flt = "视频/音频 (*.mp4 *.m4a)"
        else:
            flt = "WAV 音频 (*.wav)"
        target, _ = QFileDialog.getSaveFileName(
            self, "另存为", os.path.basename(self.current_path), flt)
        if not target:
            return
        src = os.path.normcase(os.path.abspath(self.current_path))
        if os.path.normcase(os.path.abspath(target)) == src:
            self.lbl_msg.setText("这就是当前文件本身，不需要另存")
            return
        import shutil
        try:
            shutil.copyfile(self.current_path, target)
            self.lbl_msg.setText("已保存到 " + target)
        except OSError as exc:
            QMessageBox.warning(self, "保存失败", "无法写入目标文件：%s" % exc)


def main():
    sys.excepthook = log_exc
    os.makedirs(OUT_DIR, exist_ok=True)
    if DUB_DIR not in sys.path:
        sys.path.insert(0, DUB_DIR)

    # 单实例：已有窗口就把它叫到前面，直接退出
    import socket
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", 9879))
    except OSError:
        import ctypes
        hwnd = ctypes.windll.user32.FindWindowW(None, "曼波配音工作台")
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        return

    app = QApplication(sys.argv)
    app.setStyleSheet(APP_QSS)
    app.setFont(QFont("Microsoft YaHei UI", 10))
    win = MainWindow()
    win.show()

    if os.environ.get("MAMBO_TAB") == "video":
        win.tabs.setCurrentIndex(1)
    test_video = os.environ.get("MAMBO_TEST_VIDEO")
    if test_video:
        win.set_video(test_video)
    if os.environ.get("MAMBO_TEST_DUB"):
        QTimer.singleShot(2500, win.on_convert)
    test_text = os.environ.get("MAMBO_TEST_TEXT")
    if test_text:
        win.editor.setPlainText(test_text)
        QTimer.singleShot(3200, win.on_generate)

    shot = os.environ.get("MAMBO_SHOT")
    if shot:
        def do_shot():
            win.grab().save(shot)
            if os.environ.get("MAMBO_DUMP"):
                open(os.environ["MAMBO_DUMP"], "w", encoding="utf-8").write(
                    win.vlog.toPlainText())
            app.quit()
        QTimer.singleShot(int(os.environ.get("MAMBO_SHOT_DELAY", "2600")), do_shot)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
