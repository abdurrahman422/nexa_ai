"""Local owner enrollment and speaker verification for live microphone audio."""

import argparse
from collections import deque
from contextlib import contextmanager
import os
from pathlib import Path
import tempfile
from threading import Event, Lock
from time import monotonic
from urllib.request import urlopen

import numpy as np


RATE = 16000
FRAME_SAMPLES = 320  # 20 ms at 16 kHz
FRAME_BYTES = FRAME_SAMPLES * 2
SILENCE_RMS = 0.004
LIVE_SPEECH_RMS = 0.0015
THRESHOLD = 0.65
PROFILE_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "NexaAI" / "owner-voice"
PROFILE = PROFILE_DIR / "owner.npy"
MODEL = PROFILE_DIR / "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx"
MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    f"speaker-recongition-models/{MODEL.name}"
)
ENROLLING = Event()
MIC_LOCK = Lock()
profile_revision = 0


def set_enabled(enabled):
    from memory.config_manager import save_owner_voice_enabled

    global profile_revision
    save_owner_voice_enabled(enabled)
    profile_revision += 1


def _extractor():
    if not MODEL.is_file():
        raise FileNotFoundError("Speaker model is missing. Run owner enrollment again.")
    import sherpa_onnx

    return sherpa_onnx.SpeakerEmbeddingExtractor(
        sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=str(MODEL), num_threads=1, provider="cpu"
        )
    )


def _embedding(extractor, samples):
    stream = extractor.create_stream()
    stream.accept_waveform(RATE, samples)
    stream.input_finished()
    if not extractor.is_ready(stream):
        raise ValueError("Too little audio to verify the speaker.")
    value = np.asarray(extractor.compute(stream), dtype=np.float32)
    norm = np.linalg.norm(value)
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("Invalid speaker embedding.")
    return value / norm


def _unit_mean(embeddings):
    center = np.mean(embeddings, axis=0)
    norm = np.linalg.norm(center)
    if not np.isfinite(norm) or norm <= 0:
        raise ValueError("The voice profile could not be created. Please record again.")
    return center / norm


def _voice_profile(references):
    references = np.asarray(references, dtype=np.float32)
    center = _unit_mean(references)
    if len(references) < 6:
        return center
    # Use consistent recordings to seed up to three different speaking styles.
    central_scores = references @ center
    clean = references[central_scores >= np.median(central_scores) - 0.12]
    if len(clean) < 6:
        return center
    seeds = [clean[np.argmax(clean @ center)]]
    for _ in range(2):
        scores = np.max(clean @ np.asarray(seeds).T, axis=1)
        index = np.argmin(scores)
        if scores[index] >= 0.95:
            break
        seeds.append(clean[index])
    memberships = np.argmax(clean @ np.asarray(seeds).T, axis=1)
    templates = [_unit_mean(clean[memberships == index]) for index in range(len(seeds))
                 if np.count_nonzero(memberships == index) >= 2]
    return np.asarray([center, *templates]) if len(templates) >= 2 else center


def _match_score(embedding, profile):
    if profile.ndim == 1:
        return float(embedding @ profile)
    center, *templates = profile @ embedding
    if center < THRESHOLD - 0.10:
        return float(center)
    best_two = np.sort(templates)[-2:]
    return max(float(center), float(np.mean(best_two)))


class OwnerVoice:
    def __init__(self):
        self.extractor = _extractor()
        self.owner = np.load(PROFILE, allow_pickle=False)
        valid_shape = self.owner.shape == (self.extractor.dim,) or (
            self.owner.ndim == 2 and 3 <= self.owner.shape[0] <= 4
            and self.owner.shape[1] == self.extractor.dim
        )
        if not valid_shape or not np.isfinite(self.owner).all():
            raise ValueError("Invalid owner profile. Enroll again.")
        import webrtcvad

        self.vad = webrtcvad.Vad(2)
        self.buffer = bytearray()
        self.preroll = deque(maxlen=8)
        self.utterance = []
        self.voiced_frames = 0
        self.quiet_frames = 0
        self.idle_frames = 0
        self.source = None
        self.last_frame = 0.0
        self.last_report = float("-inf")

    def reset(self):
        self.buffer.clear()
        self.preroll.clear()
        self.utterance.clear()
        self.voiced_frames = 0
        self.quiet_frames = 0
        self.idle_frames = 0

    def feed(self, pcm, source, timestamp):
        if len(pcm) % 2:
            self.reset()
            return []
        if source != self.source or abs(timestamp - self.last_frame) > 0.25:
            self.reset()
        self.source = source
        self.last_frame = timestamp
        self.buffer.extend(pcm)

        verified = []
        while len(self.buffer) >= FRAME_BYTES:
            frame = bytes(self.buffer[:FRAME_BYTES])
            del self.buffer[:FRAME_BYTES]
            speech = self.vad.is_speech(frame, RATE)
            if not self.utterance and not speech:
                self.preroll.append(frame)
                self.idle_frames += 1
                if self.idle_frames == 32:
                    verified.append(bytes(FRAME_BYTES * 32))
                    self.idle_frames = 0
                continue

            if not self.utterance:
                self.utterance.extend(self.preroll)
                self.preroll.clear()
                self.idle_frames = 0
            self.utterance.append(frame)
            if speech:
                self.voiced_frames += 1
                self.quiet_frames = 0
            else:
                self.quiet_frames += 1
            if self.quiet_frames < 18 and len(self.utterance) < 600:
                continue

            raw = b"".join(self.utterance)
            if self.voiced_frames >= 12:
                end = len(raw) - self.quiet_frames * FRAME_BYTES
                samples = np.frombuffer(raw[:end], dtype="<i2").astype(np.float32) / 32768
                if np.sqrt(np.mean(samples ** 2)) >= LIVE_SPEECH_RMS:
                    score = _match_score(_embedding(self.extractor, samples), self.owner)
                    accepted = score >= THRESHOLD
                    self._report(accepted)
                    if accepted:
                        # Preserve the complete command plus silence for the
                        # downstream recognizer to detect the end of the turn.
                        chunk_bytes = FRAME_BYTES * 32
                        verified.extend(raw[offset:min(offset + chunk_bytes, end)] for offset in range(0, end, chunk_bytes))
                        verified.append(bytes(FRAME_BYTES * 32))
            self.utterance.clear()
            self.voiced_frames = 0
            self.quiet_frames = 0
        return verified

    def finish(self):
        if not self.utterance:
            return []
        return self.feed(bytes(FRAME_BYTES * 32), self.source, self.last_frame)

    def _report(self, accepted):
        now = monotonic()
        if now - self.last_report >= 5:
            self.last_report = now
            status = "accepted owner speech" if accepted else "speech did not match the enrolled owner"
            print(f"[Owner voice] {status}.", flush=True)


def prepare_model(cancel=None):
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    if MODEL.is_file():
        return _extractor()
    with tempfile.TemporaryDirectory(dir=PROFILE_DIR) as temporary:
        staged_model = Path(temporary) / MODEL.name
        with urlopen(MODEL_URL, timeout=20) as response, staged_model.open("wb") as target:
            while chunk := response.read(65536):
                if cancel is not None and cancel.is_set():
                    return None
                target.write(chunk)
        staged_model.replace(MODEL)
    return _extractor()


def save_profile(profile):
    global profile_revision
    with tempfile.TemporaryDirectory(dir=PROFILE_DIR) as temporary:
        staged_profile = Path(temporary) / PROFILE.name
        np.save(staged_profile, profile, allow_pickle=False)
        staged_profile.replace(PROFILE)
    profile_revision += 1


@contextmanager
def _recording_source(device, cancel):
    import sounddevice as sd

    while not MIC_LOCK.acquire(timeout=0.1):
        if cancel.is_set():
            yield None
            return
    try:
        if cancel.is_set():
            yield None
            return
        try:
            stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16", device=device)
        except sd.PortAudioError:
            if device is None:
                raise
            stream = sd.InputStream(samplerate=RATE, channels=1, dtype="int16")
        with stream:
            def read(count):
                samples, _overflow = stream.read(count)
                return samples.ravel().astype(np.float32) / 32768

            yield read
    finally:
        MIC_LOCK.release()


def record_profile(seconds, device, cancel, progress):
    """Capture speech in short segments and retain only the speaker embeddings."""
    import webrtcvad

    extractor = prepare_model(cancel)
    if extractor is None or cancel.is_set():
        return False
    references = []
    validation = []
    usable_clips = 0
    vad = webrtcvad.Vad(2)
    voiced_samples = 0
    segment_voiced_samples = 0
    with _recording_source(device, cancel) as read:
        if read is None:
            return False
        progress(0, 0.0, 0)
        peak = 0.0
        preflight_voiced = 0
        for _ in range(15):
            if cancel.is_set():
                return False
            samples = read(RATE)
            levels = np.mean(samples.reshape(-1, 160) ** 2, axis=1)
            level = float(np.sqrt(levels.max(initial=0)))
            peak = max(peak, level)
            progress(0, level, 0)
            preflight_voiced += _speech_frames(vad, samples).size * 320
            if preflight_voiced >= RATE // 2:
                break
        else:
            if cancel.is_set():
                return False
            print(f"[Owner voice] Microphone check failed (device={device}, peak frame RMS={peak:.6f}).", flush=True)
            raise ValueError("No clear input during the microphone check. Select another microphone and try again.")
        segment = []
        for elapsed in range(1, seconds + 1):
            if cancel.is_set():
                return False
            samples = read(RATE)
            if cancel.is_set():
                return False
            frames = samples[:samples.size // 160 * 160].reshape(-1, 160)
            levels = np.mean(frames ** 2, axis=1)
            level = float(np.sqrt(levels.max(initial=0)))
            voiced = _speech_frames(vad, samples).size * 320
            voiced_samples += voiced
            segment_voiced_samples += voiced
            segment.append(samples)
            if elapsed % 3 == 0 or elapsed == seconds:
                if segment_voiced_samples >= RATE // 2:
                    audio = np.concatenate(segment)
                    speech = _speech_frames(webrtcvad.Vad(2), audio)
                    if speech.size >= 25:
                        usable_clips += 1
                        first, last = speech[0], speech[-1] + 1
                        clip = audio[first * 320:last * 320]
                        if usable_clips % 3 == 0:
                            probes = []
                            for start in range(0, len(clip) - 10239, 10240):
                                probe = clip[start:start + 10240]
                                if _speech_frames(webrtcvad.Vad(2), probe).size >= 16:
                                    probes.append(_embedding(extractor, probe))
                            if probes:
                                validation.extend(probes)
                            else:
                                references.append(_embedding(extractor, clip))
                        else:
                            references.append(_embedding(extractor, clip))
                segment.clear()
                segment_voiced_samples = 0
            progress(elapsed, level, voiced_samples // RATE)
    if cancel.is_set():
        return False
    if voiced_samples < RATE * max(2, seconds // 10) or len(references) < max(2, seconds // 30):
        raise ValueError(
            f"Only {voiced_samples // RATE} seconds of clear input were detected. Check your microphone and try again."
        )
    if len(validation) < 2:
        raise ValueError("Not enough consistent speech to test the new profile. Try again in a quiet room.")
    center = _unit_mean(references)
    profile = _voice_profile(references)
    baseline = sum(_match_score(sample, center) >= THRESHOLD for sample in validation)
    matched = sum(_match_score(sample, profile) >= THRESHOLD for sample in validation)
    if matched <= baseline:
        profile, matched = center, baseline
    print(f"[Owner voice] Enrollment validation: {matched}/{len(scores)} short samples matched.", flush=True)
    if matched < max(2, (len(scores) + 1) // 2):
        raise ValueError("The new profile did not reliably recognize the test phrases. Try again closer to your microphone.")
    save_profile(profile)
    return True


def _speech_frames(vad, samples):
    frame_size = FRAME_SAMPLES
    frames = samples[:samples.size // frame_size * frame_size].reshape(-1, frame_size)
    pcm = (np.clip(frames, -1, 32767 / 32768) * 32768).astype("<i2")
    return np.asarray([
        index for index, frame in enumerate(pcm)
        if vad.is_speech(frame.tobytes(), RATE)
        and np.mean(frames[index] ** 2) >= LIVE_SPEECH_RMS ** 2
    ], dtype=np.intp)


def enroll():
    import sounddevice as sd

    if not MODEL.is_file():
        print("Downloading the local speaker model...")
    extractor = prepare_model()
    references = []
    for index in range(4):
        input(f"Sample {index + 1}/4. Press Enter, then speak naturally for 3 seconds. ")
        samples = sd.rec(3 * RATE, samplerate=RATE, channels=1, dtype="float32")
        sd.wait()
        samples = samples.ravel()
        if np.mean(samples ** 2) < SILENCE_RMS ** 2:
            raise ValueError("Microphone recording is too quiet. Retry closer to the mic.")
        references.append(_embedding(extractor, samples))
    save_profile(_voice_profile(references))
    print("Owner voice enrolled. Restart Nexa to activate verification.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Enroll the Nexa desktop owner locally.")
    parser.add_argument("action", choices=["enroll"])
    parser.parse_args()
    enroll()
