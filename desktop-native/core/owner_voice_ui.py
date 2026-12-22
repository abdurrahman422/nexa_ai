"""Owner voice enrollment from the desktop settings."""

from threading import Event, Thread

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from core import audio_devices, owner_voice
from memory.config_manager import get_input_device, get_owner_voice_enabled


PROMPTS = {
    "বাংলা": (
        "নেক্সা, আজ আমার তিনটা কাজ আছে। প্রথমে দিনের কাজগুলো দেখাও। এরপর বলো, কোনটা আগে করা উচিত। এবার তোমার আজকের পরিকল্পনা নিজের ভাষায় বলো।",
        "নেক্সা, আমার পড়ার জন্য একটা নোট খোলো। এই নোটের মূল কথাগুলো আলাদা করে রাখো। এখন যে বিষয়টা শিখতে চাও, সেটা নিয়ে কিছুক্ষণ বলো।",
        "নেক্সা, বিকেলে একটা কাজ মনে করিয়ে দিও। সম্ভাব্য সময়গুলো বলো। এবার গত সপ্তাহের একটা ব্যস্ত দিনের গল্প বলো।",
        "নেক্সা, আমার কম্পিউটারের ভলিউম একটু কমাও। তারপর মাইক্রোফোনের সেটিংস দেখাও। নিজের কাজের জায়গা কেমন, সেটা বর্ণনা করো।",
        "নেক্সা, এই লেখাটা সহজ বাংলায় বুঝিয়ে দাও। গুরুত্বপূর্ণ অংশগুলো আবার পড়ে শোনাও। এবার পছন্দের একটা বই বা সিনেমার গল্প বলো।",
        "নেক্সা, আগামীকালের জন্য একটা তালিকা বানাও। তালিকাটা আমি পরে বদলাতে পারব। এখন ছুটির দিনে তুমি কী কী করতে ভালোবাসো, সেটা বলো।",
        "নেক্সা, এই প্রশ্নটার উত্তর একটু ছোট করে বলো। আমি আরেকটা প্রশ্ন করতে চাই। নিজের ভাষায় তিনটা প্রশ্ন করো এবং উত্তরও বলো।",
        "নেক্সা, আমার আজকের কাজগুলো সময় অনুযায়ী সাজিয়ে দাও। কীভাবে কোনো নতুন কাজের প্রস্তুতি নাও, সেটা ধাপে ধাপে বলো।",
        "নেক্সা, পাঁচ, বারো, সাতাশ, তেতাল্লিশ এবং একশো আট সংখ্যাগুলো লিখে রাখো। এবার কয়েকটা তারিখ ও সময় স্বাভাবিকভাবে বলো।",
        "নেক্সা, একটু অপেক্ষা করো। আগের কথাটা আবার বলো। তারপর পরের কাজ শুরু করো। বন্ধুর সঙ্গে কথা বলার মতো করে একটা ছোট ঘটনা বর্ণনা করো।",
        "নেক্সা, এই নোটটার শিরোনাম বদলাও। তারপর শেষের বাক্যটা আমাকে পড়ে শোনাও। এবার তোমার নিজের ভাষায় কয়েকটা ছোট ও কয়েকটা লম্বা কমান্ড বলো।",
        "নেক্সা, আজ আমরা কী কী করলাম, সেটার একটা সারাংশ দাও। তুমি নেক্সাকে সাধারণত যেসব কাজ করতে বলবে, সেগুলো একে একে বলো।",
    ),
    "English": (
        "Nexa, show me my tasks for today. Tell me which one needs my attention first. Describe your plans for the rest of the day in your own words.",
        "Nexa, open a note and write down the main ideas. Talk about a subject you would like to learn and what you already know about it.",
        "Nexa, remind me to do something this afternoon. Suggest a time when I am free. Tell the story of a busy day you had last week.",
        "Nexa, turn the volume down a little and show me the microphone settings. Describe the room and the desk where you usually work.",
        "Nexa, explain this paragraph in plain language. Read the important parts back to me. Describe a book or film you remember clearly.",
        "Nexa, make a short list for tomorrow. Put the most important task first. Describe how you like to spend a day when you have no plans.",
        "Nexa, give me a shorter answer. I have another question. Ask three questions out loud and then answer each one in your own words.",
        "Nexa, sort my work by time and tell me how long each task might take. Explain how you prepare for something you have never done before.",
        "Nexa, write down five, twelve, twenty-seven, forty-three, and one hundred and eight. Say a few different dates and times naturally.",
        "Nexa, wait a moment. Repeat what you just said, then move to the next task. Talk about a small event as if you were telling a friend.",
        "Nexa, change the title of this note and read the last sentence. Say several short and long commands you would actually use.",
        "Nexa, summarize what we worked on today. Talk through the kinds of things you would like to ask Nexa to do for you.",
    ),
}


class OwnerVoicePanel(QWidget):
    progress = pyqtSignal(int, float, int)
    finished = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False
        self.cancel_recording = Event()
        self.duration = 300
        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        self.owner_only = QCheckBox("Owner Voice verification")
        self.owner_only.setChecked(get_owner_voice_enabled())
        self.owner_only.toggled.connect(self._toggle_verification)
        layout.addWidget(self.owner_only)
        mode_help = QLabel("On allows only matching voices. Off accepts commands from anyone using the microphone.")
        mode_help.setWordWrap(True)
        layout.addWidget(mode_help)

        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        note = QLabel(
            "Read each prompt, then keep talking about it in your own words until the next one. "
            "Recording stays on this computer. Nexa pauses live mic input during enrollment."
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        options = QHBoxLayout()
        self.language = QComboBox()
        self.language.addItems(PROMPTS.keys())
        self.language.setAccessibleName("Script language")
        self.duration_picker = QComboBox()
        self.duration_picker.addItem("5 minutes", 300)
        self.duration_picker.addItem("10 minutes", 600)
        self.duration_picker.addItem("30 seconds (quick re-enrollment)", 30)
        self.duration_picker.setAccessibleName("Recording duration")
        options.addWidget(QLabel("Script language"))
        options.addWidget(self.language)
        options.addWidget(QLabel("Duration"))
        options.addWidget(self.duration_picker)
        layout.addLayout(options)

        self.microphone = QComboBox()
        self.microphone.setAccessibleName("Enrollment microphone")
        self.microphone.addItem("System default microphone", False)
        self.microphone.addItem("Microphone selected in Audio devices", True)
        layout.addWidget(self.microphone)

        self.script = QLabel()
        self.script.setWordWrap(True)
        layout.addWidget(self.script)
        self.bar = QProgressBar()
        self.bar.setAccessibleName("Recording progress")
        self.bar.hide()
        layout.addWidget(self.bar)
        self.mic_level = QProgressBar()
        self.mic_level.setAccessibleName("Microphone level")
        self.mic_level.setFormat("Microphone level")
        self.mic_level.hide()
        layout.addWidget(self.mic_level)
        buttons = QHBoxLayout()
        self.start = QPushButton()
        self.stop = QPushButton("Cancel recording")
        self.stop.hide()
        buttons.addWidget(self.start)
        buttons.addWidget(self.stop)
        layout.addLayout(buttons)

        self.start.clicked.connect(self._start)
        self.stop.clicked.connect(self._cancel)
        self.progress.connect(self._show_progress)
        self.finished.connect(self._finish)
        self.language.currentTextChanged.connect(lambda: self._show_prompt(0))
        self._finish("")

    def _toggle_verification(self, enabled):
        try:
            owner_voice.set_enabled(enabled)
        except OSError as exc:
            self.owner_only.blockSignals(True)
            self.owner_only.setChecked(not enabled)
            self.owner_only.blockSignals(False)
            self.status.setText(f"Could not save the Owner Voice setting. {exc}")
            return
        self._finish("")

    def _show_prompt(self, index):
        prompts = PROMPTS[self.language.currentText()]
        self.script.setText(f"{index + 1}/{len(prompts)}  {prompts[index]}")

    def _start(self):
        if self.busy:
            return
        self.busy = True
        self.duration = self.duration_picker.currentData()
        self.microphone_name = get_input_device() if self.microphone.currentData() else ""
        self.cancel_recording.clear()
        owner_voice.ENROLLING.set()
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.stop.show()
        self.language.setEnabled(False)
        self.duration_picker.setEnabled(False)
        self.microphone.setEnabled(False)
        self.owner_only.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.status.setText("Preparing the microphone and local voice model…")
        Thread(target=self._record, daemon=True).start()

    def _cancel(self):
        self.cancel_recording.set()
        self.stop.setEnabled(False)
        self.status.setText("Canceling…")

    def _record(self):
        try:
            device = audio_devices.resolve(self.microphone_name, "input")
            saved = owner_voice.record_profile(
                self.duration, device, self.cancel_recording, self.progress.emit
            )
            result = "Owner voice saved." if saved else "Recording canceled."
        except Exception as exc:
            result = f"Enrollment failed. {exc}"
            print(f"[Owner voice] {result}", flush=True)
        finally:
            owner_voice.ENROLLING.clear()
        self.finished.emit(result)

    def _show_progress(self, elapsed, level, voiced_seconds):
        if self.cancel_recording.is_set():
            return
        prompts = PROMPTS[self.language.currentText()]
        prompt_count = 3 if self.duration == 30 else len(prompts)
        index = min(elapsed * prompt_count // self.duration, prompt_count - 1)
        self._show_prompt(index)
        self.bar.setRange(0, self.duration)
        self.bar.setValue(elapsed)
        self.mic_level.setValue(min(100, round(level * 1000)))
        self.mic_level.show()
        remaining = self.duration - elapsed
        self.status.setText(
            "Say a sentence to check your microphone. The timer starts when input is detected."
            if not elapsed else
            f"Recording locally. {remaining // 60}:{remaining % 60:02d} remaining. "
            f"Clear input detected for {voiced_seconds} seconds."
            if remaining else "Saving your voice profile…"
        )

    def _finish(self, result):
        self.busy = False
        enrolled = owner_voice.PROFILE.exists()
        self.start.setText("Record owner voice again" if enrolled else "Start recording")
        self.start.setEnabled(True)
        self.language.setEnabled(True)
        self.duration_picker.setEnabled(True)
        self.microphone.setEnabled(True)
        self.owner_only.setEnabled(True)
        self.stop.hide()
        self.bar.hide()
        self.mic_level.hide()
        self._show_prompt(0)
        if not self.owner_only.isChecked():
            current = "Verification is off. Microphone commands are open to all voices."
        elif enrolled:
            current = "Verification is on. Microphone commands require a voice match."
        else:
            current = "Verification is on. Record the owner's voice to enable microphone commands."
        self.status.setText(f"{result}\n{current}" if result else current)
