"""J.A.R.V.I.S. desktop interface."""
from __future__ import annotations

import html
import sys
import threading
import math

from PySide6.QtCore import Qt, QThread, Signal, Slot, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget,
    QMessageBox,
)

from jarvis_core import JARVIS
from ai_settings_dialog import AISettingsDialog
from MEMORIES.memory_manager import load_config
from speech import set_speech_state_callback
from updater import check_for_updates, install_updates


class Orb(QWidget):
    """Animated orb reflecting the current assistant state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.phase = 0.0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)
        self.setMinimumSize(210, 210)

    def set_state(self, state):
        self.state = state
        self.update()

    def _tick(self):
        self.phase = (self.phase + 0.055) % math.tau
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        cx, cy = self.width() / 2, self.height() / 2
        base = side * 0.30
        active = self.state in ("listening", "processing", "speaking")
        pulse = (1.0 + math.sin(self.phase * (1.7 if active else 0.55))) * 0.5
        radius = base * (1.0 + (0.075 * pulse if active else 0.018 * pulse))
        color = QColor("#57d7ff")
        if self.state == "processing":
            color = QColor("#9a91ff")
        elif self.state == "speaking":
            color = QColor("#63e6bd")

        for index, scale in enumerate((1.48, 1.25, 1.0)):
            alpha = 22 + int(24 * pulse) if index == 0 else 34 + int(32 * pulse)
            pen = QPen(QColor(color.red(), color.green(), color.blue(), alpha))
            pen.setWidth(2 if index == 2 else 1)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(
                int(cx - radius * scale), int(cy - radius * scale),
                int(radius * 2 * scale), int(radius * 2 * scale)
            )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#10283b"))
        painter.drawEllipse(int(cx-radius*.78), int(cy-radius*.78),
                            int(radius*1.56), int(radius*1.56))
        painter.setBrush(color)
        painter.setOpacity(0.18 + 0.10 * pulse)
        painter.drawEllipse(int(cx-radius*.48), int(cy-radius*.48),
                            int(radius*.96), int(radius*.96))
        painter.setOpacity(1.0)
        painter.setPen(QPen(color, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(int(cx-radius*.34), int(cy-radius*.34),
                            int(radius*.68), int(radius*.68))
        painter.end()


class CommandWorker(QThread):
    completed = Signal(str, str)
    response_chunk = Signal(str)
    status = Signal(str)

    def __init__(self, assistant):
        super().__init__()
        self.assistant = assistant
        self._commands = []
        self._condition = threading.Condition()
        self._stopping = False

    def submit(self, command, speak_response=False):
        with self._condition:
            self._commands.append((command, speak_response))
            self._condition.notify()

    def stop(self):
        with self._condition:
            self._stopping = True
            self._condition.notify_all()
        self.wait(5000)

    def run(self):
        while True:
            with self._condition:
                while not self._commands and not self._stopping:
                    self._condition.wait()
                if self._stopping and not self._commands:
                    return
                command, speak_response = self._commands.pop(0)
            self.status.emit("processing")
            try:
                response = self.assistant.process_command(
                    command,
                    speak_response=speak_response,
                    on_sentence=self.response_chunk.emit,
                    show_thinking=False,
                )
            except Exception as exc:
                response = f"I encountered an error: {exc}"
            self.completed.emit(command, str(response or ""))



class UpdateWorker(QThread):
    """Run Git update checks/installations away from the UI thread."""

    result = Signal(bool, str, bool)

    def __init__(self, operation):
        super().__init__()
        self.operation = operation

    def run(self):
        try:
            outcome = (
                check_for_updates()
                if self.operation == "check"
                else install_updates()
            )
            self.result.emit(
                bool(outcome.get("success")),
                str(outcome.get("message", "Update operation finished.")),
                bool(outcome.get("available", False)),
            )
        except Exception as exc:
            self.result.emit(False, f"Update operation failed: {exc}", False)


class VoiceCaptureWorker(QThread):
    recognized = Signal(str)
    status = Signal(str)
    error = Signal(str)
    ready = Signal()

    def __init__(self):
        super().__init__()
        self._requests = threading.Event()
        self._stopping = threading.Event()

    def request_capture(self):
        self._requests.set()

    def stop(self):
        self._stopping.set()
        self._requests.set()
        self.wait(15000)

    def run(self):
        try:
            from faster_whisper import WhisperModel
            from jarvis_voice import record_command, transcribe_command
            self.status.emit("loading")
            whisper = WhisperModel("base", device="cpu", compute_type="int8")
            self.ready.emit()
        except Exception as exc:
            self.error.emit(f"Voice system could not start: {exc}")
            return

        while not self._stopping.is_set():
            self._requests.wait(0.1)
            if not self._requests.is_set():
                continue
            self._requests.clear()
            if self._stopping.is_set():
                break
            try:
                self.status.emit("listening")
                audio = record_command()
                if self._stopping.is_set():
                    break
                self.status.emit("processing")
                command = transcribe_command(whisper, audio)
                if command:
                    self.recognized.emit(command)
                else:
                    self.status.emit("idle")
            except Exception as exc:
                self.error.emit(f"Microphone error: {exc}")
                self.status.emit("idle")


class MainWindow(QMainWindow):
    speech_state_signal = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S.")
        self.resize(1120, 760)
        self.setMinimumSize(820, 580)
        self.assistant = JARVIS()
        self._busy = False
        self._chat_blocks = []
        self._streaming_active = False
        self._streaming_text = ""
        self.update_worker = None
        self._pending_update_install = False

        self.command_worker = CommandWorker(self.assistant)
        self.command_worker.completed.connect(self._on_response)
        self.command_worker.response_chunk.connect(self._on_response_chunk)
        self.command_worker.status.connect(self._set_status)
        self.command_worker.start()

        self.voice_worker = VoiceCaptureWorker()
        self.voice_worker.recognized.connect(self._on_voice_command)
        self.voice_worker.status.connect(self._set_status)
        self.voice_worker.error.connect(self._show_error)
        self.voice_worker.ready.connect(lambda: self._set_status("idle"))
        self.voice_worker.start()

        self.speech_state_signal.connect(self._set_status)
        set_speech_state_callback(
            lambda speaking: self.speech_state_signal.emit("speaking" if speaking else "idle")
        )
        self._build_ui()
        self._set_status("idle")
        self._append_message("assistant", "Systems online. How may I assist you?")

    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 22, 28, 24)
        outer.setSpacing(18)

        header = QHBoxLayout()
        brand = QVBoxLayout()
        name = QLabel("J.A.R.V.I.S.")
        name.setObjectName("brand")
        subtitle = QLabel("JUST A RATHER VERY INTELLIGENT SYSTEM")
        subtitle.setObjectName("subtitle")
        brand.addWidget(name)
        brand.addWidget(subtitle)
        header.addLayout(brand)
        header.addStretch(1)

        self.status_badge = QLabel("INITIALISING")
        self.status_badge.setObjectName("statusBadge")
        header.addWidget(self.status_badge)
        self.text_button = QPushButton("TEXT")
        self.voice_button = QPushButton("VOICE")
        self.text_button.setCheckable(True)
        self.voice_button.setCheckable(True)
        self.text_button.setChecked(True)
        self.text_button.clicked.connect(lambda: self._switch_view(0))
        self.voice_button.clicked.connect(lambda: self._switch_view(1))
        header.addWidget(self.text_button)
        header.addWidget(self.voice_button)
        self.settings_button = QPushButton("AI SETTINGS")
        self.settings_button.clicked.connect(self._open_ai_settings)
        header.addWidget(self.settings_button)
        self.update_button = QPushButton("CHECK FOR UPDATES")
        self.update_button.clicked.connect(self._check_for_updates)
        header.addWidget(self.update_button)
        outer.addLayout(header)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_chat_page())
        self.pages.addWidget(self._build_voice_page())
        outer.addWidget(self.pages, 1)

        footer = QLabel("AI PROVIDER  •  CONFIGURABLE  •  LOCAL OR CLOUD")
        footer.setObjectName("footer")
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(footer)
        self.setCentralWidget(root)

        self.setStyleSheet("""
            QWidget#root { background: #080e18; color: #e6f3ff; }
            QLabel#brand { color: #e8f7ff; font-size: 25px; font-weight: 700; letter-spacing: 3px; }
            QLabel#subtitle { color: #64849d; font-size: 9px; letter-spacing: 2px; }
            QLabel#footer { color: #496276; font-size: 9px; letter-spacing: 2px; padding-top: 6px; }
            QLabel#statusBadge { color: #64d9ff; background: #10283b; border: 1px solid #21445e; border-radius: 10px; padding: 7px 12px; font-size: 9px; font-weight: 700; letter-spacing: 1px; }
            QPushButton { background: #102234; color: #91aec4; border: 1px solid #203b51; border-radius: 9px; padding: 10px 15px; font-weight: 700; }
            QPushButton:hover { border-color: #4bbfe9; color: #e9faff; }
            QPushButton:checked { background: #15364d; color: #72ddff; border-color: #3daed8; }
            QTextBrowser { background: #0b1522; border: 1px solid #1b3043; border-radius: 14px; padding: 18px; color: #e3edf5; font-size: 14px; }
            QLineEdit { background: #101d2b; border: 1px solid #29445a; border-radius: 12px; padding: 14px; color: #eff9ff; font-size: 14px; }
            QLineEdit:focus { border-color: #4fc9f2; }
            QLabel#hint { color: #66849b; font-size: 11px; }
            QLabel#voiceTitle { color: #e7f7ff; font-size: 25px; font-weight: 600; letter-spacing: 5px; }
            QLabel#voiceState { color: #62d8ff; font-size: 11px; font-weight: 700; letter-spacing: 3px; }
            QLabel#voiceHint { color: #66849b; font-size: 12px; }
        """)


    def _check_for_updates(self):
        if self.update_worker is not None and self.update_worker.isRunning():
            return
        self.update_button.setEnabled(False)
        self.update_button.setText("CHECKING…")
        self.update_worker = UpdateWorker("check")
        self.update_worker.result.connect(self._on_update_check_result)
        self.update_worker.finished.connect(self._update_worker_finished)
        self.update_worker.start()

    @Slot(bool, str, bool)
    def _on_update_check_result(self, success, message, available):
        if not success:
            QMessageBox.warning(self, "J.A.R.V.I.S. Updates", message)
            return
        if not available:
            QMessageBox.information(self, "J.A.R.V.I.S. Updates", message)
            return
        answer = QMessageBox.question(
            self,
            "Update available",
            message + "\n\nWould you like J.A.R.V.I.S. to install it now?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._pending_update_install = True

    def _install_updates(self):
        if self.update_worker is not None and self.update_worker.isRunning():
            return
        self.update_button.setEnabled(False)
        self.update_button.setText("UPDATING…")
        self.update_worker = UpdateWorker("install")
        self.update_worker.result.connect(self._on_update_install_result)
        self.update_worker.finished.connect(self._update_worker_finished)
        self.update_worker.start()

    @Slot(bool, str, bool)
    def _on_update_install_result(self, success, message, available):
        if success:
            QMessageBox.information(
                self,
                "Update installed",
                message + "\n\nPlease restart J.A.R.V.I.S. to use the updated version.",
            )
        else:
            QMessageBox.warning(self, "Update failed", message)

    def _update_worker_finished(self):
        self.update_button.setEnabled(True)
        self.update_button.setText("CHECK FOR UPDATES")
        if self._pending_update_install:
            self._pending_update_install = False
            self._install_updates()

    def _open_ai_settings(self):
        dialog = AISettingsDialog(self)
        if dialog.exec():
            config = load_config().get("ai", {})
            provider = config.get("provider", "ollama").upper()
            model = config.get("model", "")
            self._append_message(
                "assistant",
                f"AI configuration updated: {html.escape(provider)} · {html.escape(model)}. "
                "The new configuration will be used for your next message."
            )

    def _build_chat_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(14)
        intro = QHBoxLayout()
        heading = QLabel("Conversation")
        heading.setStyleSheet("font-size: 18px; font-weight: 600; color: #dceefa;")
        self.language_label = QLabel("LANGUAGE  ·  ENGLISH")
        self.language_label.setObjectName("hint")
        intro.addWidget(heading)
        intro.addStretch(1)
        intro.addWidget(self.language_label)
        layout.addLayout(intro)
        self.chat = QTextBrowser()
        self.chat.setOpenExternalLinks(True)
        layout.addWidget(self.chat, 1)
        composer = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Message J.A.R.V.I.S. …")
        self.input.returnPressed.connect(self._send_text)
        self.send_button = QPushButton("SEND  ➤")
        self.send_button.clicked.connect(self._send_text)
        composer.addWidget(self.input, 1)
        composer.addWidget(self.send_button)
        layout.addLayout(composer)
        hint = QLabel("Enter to send  ·  Language extension commands will appear here when installed")
        hint.setObjectName("hint")
        layout.addWidget(hint)
        return page

    def _build_voice_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(10)
        layout.addStretch(1)
        self.orb = Orb()
        layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignCenter)
        title = QLabel("J.A.R.V.I.S.")
        title.setObjectName("voiceTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.voice_state = QLabel("VOICE SYSTEM STANDBY")
        self.voice_state.setObjectName("voiceState")
        self.voice_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.voice_state)
        self.voice_hint = QLabel("Press the button to speak. JARVIS listens until you finish.")
        self.voice_hint.setObjectName("voiceHint")
        self.voice_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.voice_hint)
        self.mic_button = QPushButton("◉   START LISTENING")
        self.mic_button.setMinimumWidth(220)
        self.mic_button.clicked.connect(self._capture_voice)
        layout.addWidget(self.mic_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return page

    def _switch_view(self, index):
        self.pages.setCurrentIndex(index)
        self.text_button.setChecked(index == 0)
        self.voice_button.setChecked(index == 1)

    def _render_chat(self):
        self.chat.setHtml("".join(self._chat_blocks))
        self.chat.verticalScrollBar().setValue(
            self.chat.verticalScrollBar().maximum()
        )

    def _assistant_block(self, message):
        safe = html.escape(str(message)).replace("\n", "<br>")
        return (
            '<div style="margin:12px 15% 12px 0; padding:13px 16px; '
            'background:#101e2d; border:1px solid #20394e; border-radius:12px;">'
            '<b style="color:#7de4c4;">J.A.R.V.I.S.</b><br>'
            f'<span>{safe}</span></div>'
        )

    def _append_message(self, role, message):
        safe = html.escape(str(message)).replace("\n", "<br>")
        if role == "user":
            block = (
                '<div style="margin:12px 0 12px 15%; padding:13px 16px; '
                'background:#17334a; border:1px solid #28506a; border-radius:12px;">'
                '<b style="color:#72dfff;">YOU</b><br>'
                f'<span>{safe}</span></div>'
            )
        else:
            block = self._assistant_block(message)
        self._chat_blocks.append(block)
        self._render_chat()

    @Slot(str)
    def _on_response_chunk(self, chunk):
        if not chunk:
            return
        self._streaming_text += chunk + " "
        if not self._streaming_active:
            self._streaming_active = True
            self._chat_blocks.append("")
        self._chat_blocks[-1] = self._assistant_block(self._streaming_text)
        self._render_chat()

    def _send_text(self):
        command = self.input.text().strip()
        if not command or self._busy:
            return
        self.input.clear()
        self._append_message("user", command)
        self._submit_command(command)

    def _submit_command(self, command, speak_response=False):
        self._busy = True
        self.send_button.setEnabled(False)
        self.mic_button.setEnabled(False)
        self.command_worker.submit(command, speak_response=speak_response)

    @Slot(str, str)
    def _on_response(self, command, response):
        if response.strip():
            if self._streaming_active:
                self._chat_blocks[-1] = self._assistant_block(response)
                self._render_chat()
            else:
                self._append_message("assistant", response)
        self._streaming_active = False
        self._streaming_text = ""
        self._busy = False
        self.send_button.setEnabled(True)
        self.mic_button.setEnabled(True)
        if self.pages.currentIndex() == 1:
            self.voice_hint.setText("Ready when you are.")
        self._set_status("idle")

    def _capture_voice(self):
        if self._busy or not self.voice_worker.isRunning():
            return
        self._set_status("listening")
        self.voice_hint.setText("Listening… speak naturally, then pause.")
        self.mic_button.setEnabled(False)
        self.voice_worker.request_capture()

    @Slot(str)
    def _on_voice_command(self, command):
        self._append_message("user", command)
        self._submit_command(command, speak_response=True)

    @Slot(str)
    def _set_status(self, state):
        if state == "idle" and self._busy:
            state = "processing"
        labels = {
            "idle": "SYSTEM READY",
            "loading": "LOADING VOICE MODEL",
            "listening": "LISTENING",
            "processing": "PROCESSING",
            "speaking": "SPEAKING",
        }
        label = labels.get(state, str(state).upper())
        self.status_badge.setText(label)
        if hasattr(self, "voice_state"):
            self.voice_state.setText(label)
        if hasattr(self, "orb"):
            self.orb.set_state(state)
        if state == "listening":
            self.mic_button.setText("◉   LISTENING")
        elif state in ("processing", "speaking", "loading"):
            self.mic_button.setText("PLEASE WAIT")
        else:
            self.mic_button.setText("◉   START LISTENING")
            if not self._busy:
                self.mic_button.setEnabled(True)

    @Slot(str)
    def _show_error(self, message):
        self._append_message("assistant", message)
        self._set_status("idle")
        self.mic_button.setEnabled(True)

    def closeEvent(self, event):
        self.voice_worker.stop()
        self.command_worker.stop()
        set_speech_state_callback(None)
        try:
            self.assistant.shutdown()
        except Exception:
            pass
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setFont(QFont("Sans Serif", 10))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
