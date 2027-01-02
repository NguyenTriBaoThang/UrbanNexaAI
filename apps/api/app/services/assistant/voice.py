"""Local-only speech. Neither audio nor synthesis requests enter chat history."""
from __future__ import annotations

import io
import re
import threading
import wave
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path

DIRECTORY = Path.home() / ".cache" / "urbannexa" / "voice"
VI_MODEL = "vi_VN-vais1000-medium.onnx"
GENTLE_MODEL = "maiphuong.onnx"
MAX_AUDIO = 20 * 16000 * 2
MODELS = {"accurate": "phowhisper-small", "fast": "phowhisper-base", "whisper": "whisper-base"}
_capacity = threading.BoundedSemaphore(1)


class VoiceBusy(Exception):
    pass


class VoiceUnavailable(Exception):
    pass


def model_path(mode: str) -> Path:
    return DIRECTORY if mode == "whisper" else DIRECTORY / MODELS[mode]


def installed(mode: str) -> bool:
    required = ("tokenizer.json", "model.bin", "config.json")
    extra = ("vocabulary.txt",) if mode == "whisper" else ("vocabulary.json", "preprocessor_config.json")
    return find_spec("faster_whisper") is not None and all(
        (model_path(mode) / name).is_file() for name in (*required, *extra)
    )


def effective_mode(language: str, preferred: str) -> str:
    if language == "vi" and preferred in ("accurate", "fast") and installed(preferred):
        return preferred
    # Also supports installations with only the original multilingual model.
    return "whisper"


@lru_cache(maxsize=1)
def _recognizer(mode: str):
    from faster_whisper import WhisperModel

    # A missing tokenizer can otherwise trigger the library's remote fallback.
    if not installed(mode):
        raise VoiceUnavailable
    return WhisperModel(str(model_path(mode)), device="cpu", compute_type="int8", cpu_threads=2, local_files_only=True)


@lru_cache(maxsize=1)
def _speaker(model: str):
    from piper_tts import PiperVoice

    return PiperVoice.load(DIRECTORY / model)


# PhoWhisper spells out amounts, including the ones the planner reads as digits.
# Restrict formatting to complete, counted quantities. Never replace bare words
# such as "ba", a weekday or the name of a place.
_DIGITS = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9}
_ONES = {**_DIGITS, "mốt": 1, "tư": 4, "lăm": 5}
_QUANTITY = re.compile(
    rf"\b(?P<number>(?:(?:{'|'.join(_ONES)}|mười|mươi|trăm|lẻ|linh)\s+){{1,6}})"
    r"(?P<unit>triệu|nghìn|ngàn|người|ngày|giờ|phút)\b(?P<half>\s+rưỡi\b)?", re.IGNORECASE,
)


def _number(words: list[str]) -> int | None:
    hundreds = 0
    if len(words) >= 2 and words[0] in _DIGITS and words[1] == "trăm":
        hundreds = _DIGITS[words[0]] * 100
        words = words[2:]
        if not words:
            return hundreds
        if words[0] in ("lẻ", "linh") and len(words) == 2 and words[1] in _DIGITS:
            return hundreds + _DIGITS[words[1]]
    if words[0] == "mười":
        tens, tail = 10, words[1:]
    elif len(words) >= 2 and words[0] in _DIGITS and words[1] == "mươi":
        tens, tail = _DIGITS[words[0]] * 10, words[2:]
    else:
        return _DIGITS.get(words[0]) if not hundreds and len(words) == 1 else None
    if not tail:
        return hundreds + tens
    if len(tail) == 1 and tail[0] in _ONES:
        return hundreds + tens + _ONES[tail[0]]
    return None


def format_vi_quantities(text: str) -> str:
    def render(match: re.Match[str]) -> str:
        if re.search(r"\b(?:thứ|phẩy|chấm|tỷ|tỉ|\d+)\s+$", text[:match.start()], re.I):
            return match[0]
        value = _number(match["number"].lower().split())
        unit = match["unit"].lower()
        if value is None:
            return match[0]
        if match["half"]:
            if unit == "triệu":
                return f"{value},5 triệu"
            if unit == "giờ" and value < 24:
                return f"{value}:30"
            return match[0]
        return f"{value} {unit}"

    formatted = _QUANTITY.sub(render, text)
    # A compound amount must remain one budget for the slot extractor.
    return re.sub(
        r"(?<![\d.,])\b(\d{1,3}) triệu (\d{1,3}) (?:nghìn|ngàn)\b(?: đồng)?",
        lambda m: f"{int(m[1]) * 1_000_000 + int(m[2]) * 1000} đồng",
        formatted, flags=re.I,
    )


def transcribe(pcm: bytes, language: str, mode: str) -> str:
    import numpy as np

    audio = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    prompt = None
    if language == "vi" and mode == "whisper":
        # Short commands need different vocabulary. Keep affirmative phrases out of the prompt.
        active = np.flatnonzero(np.abs(audio) > 0.02)
        prompt = (
            "Chọn phương án số mấy? Tôi đến trễ. Trời mưa. Dừng nghe. Đi du lịch Sài Gòn."
            if active.size and active[-1] - active[0] < 2 * 16000
            else "Du lịch Sài Gòn, cà phê, lịch sử, lịch trình, đến trễ, phương án, ngân sách."
        )
    segments, _ = _recognizer(mode).transcribe(
        audio, language=language, beam_size=3, temperature=0, condition_on_previous_text=False,
        initial_prompt=prompt, no_repeat_ngram_size=4,
        vad_filter=True, vad_parameters={"min_silence_duration_ms": 450},
    )
    # Reject the whole utterance on uncertainty. Dropping just one segment could lose a negation.
    parts = []
    for segment in segments:
        if segment.no_speech_prob >= 0.75 or segment.avg_logprob < -0.75:
            return ""
        parts.append(segment.text.strip())
    text = " ".join(parts).strip()
    return format_vi_quantities(text) if language == "vi" else text


def speak_vi(text: str, style: str = "gentle") -> bytes:
    from piper_tts import SynthesisConfig

    model = VI_MODEL
    config = None
    if style == "gentle":
        # Older installations can still apply the pacing to their original voice.
        if all((DIRECTORY / name).is_file() for name in (GENTLE_MODEL, GENTLE_MODEL + ".json")):
            model = GENTLE_MODEL
        config = SynthesisConfig(
            length_scale=1.10, noise_scale=0.50, noise_w_scale=0.52, volume=0.84, sentence_silence=0.12,
        )
    audio = io.BytesIO()
    with wave.open(audio, "wb") as output:
        _speaker(model).synthesize_wav(text, output, syn_config=config)
    return audio.getvalue()


def process(fn, *args):
    # Bound CPU and memory even if clients disconnect while inference is still running.
    if not _capacity.acquire(blocking=False):
        raise VoiceBusy
    try:
        return fn(*args)
    except Exception as exc:
        raise VoiceUnavailable from exc
    finally:
        _capacity.release()
