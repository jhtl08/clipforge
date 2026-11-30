"""Speech-to-text with faster-whisper."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .config import TranscribeConfig
from .jobs import Job, write_json


def _model_dir() -> str:
    return os.environ.get("HF_HOME", "/models")


def transcribe_audio(
    audio_path: Path,
    config: TranscribeConfig,
    *,
    model_name: str | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    """Run faster-whisper on an audio file and return the normalized payload."""
    from faster_whisper import WhisperModel

    model = model_name or config.model
    lang = language or config.language
    model_obj = WhisperModel(
        model,
        device="cpu",
        compute_type=config.compute_type,
        cpu_threads=config.cpu_threads,
        download_root=_model_dir(),
    )
    segments_iter, info = model_obj.transcribe(
        str(audio_path),
        language=lang,
        beam_size=config.beam_size,
        vad_filter=config.vad,
        word_timestamps=True,
        condition_on_previous_text=False,
        initial_prompt="This is a podcast or interview. Use punctuation and capitalization.",
    )

    segments: list[dict[str, Any]] = []
    words: list[dict[str, Any]] = []
    last_text = ""
    for segment in segments_iter:
        text = (segment.text or "").strip()
        if not text:
            continue
        if getattr(segment, "no_speech_prob", 0.0) > 0.6 and getattr(segment, "avg_logprob", 0.0) < -1.0:
            continue
        if text.lower() == last_text:
            continue
        last_text = text.lower()
        segments.append(
            {
                "start": round(float(segment.start), 3),
                "end": round(float(segment.end), 3),
                "text": text,
                "avg_logprob": round(float(getattr(segment, "avg_logprob", 0.0)), 4),
                "no_speech_prob": round(float(getattr(segment, "no_speech_prob", 0.0)), 4),
            }
        )
        for word in segment.words or []:
            token = (word.word or "").strip()
            if not token:
                continue
            start = float(word.start)
            end = float(word.end)
            if end <= start:
                end = start + 0.05
            words.append(
                {
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "word": token,
                    "prob": round(float(getattr(word, "probability", 0.0) or 0.0), 4),
                }
            )
        if len(segments) % 25 == 0:
            print(f"  transcribed {len(segments)} segments / {len(words)} words...", flush=True)

    if not words:
        raise RuntimeError("transcription produced no words; check the source audio")

    return {
        "model": model,
        "language": lang,
        "segments": segments,
        "words": words,
        "whisper_language": getattr(info, "language", None),
        "language_probability": getattr(info, "language_probability", None),
    }


def transcribe(
    job: Job,
    config: TranscribeConfig,
    *,
    model_name: str | None = None,
    language: str | None = None,
    force: bool = False,
) -> dict[str, Any]:
    transcript_path = job.path / "transcript.json"
    model = model_name or config.model
    lang = language or config.language

    if transcript_path.exists() and not force:
        cached = json.loads(transcript_path.read_text(encoding="utf-8"))
        if cached.get("model") == model and cached.get("language") == lang:
            job.stage("transcribe", "skipped", model=model, reason="cached")
            return cached

    audio_path = job.path / job.data.get("artifacts", {}).get("audio", "audio.wav")
    if not audio_path.exists():
        raise FileNotFoundError(f"audio artifact missing: {audio_path}")

    job.stage("transcribe", "running", model=model, language=lang)
    payload = transcribe_audio(audio_path, config, model_name=model, language=lang)
    payload["duration"] = job.data.get("source", {}).get("duration")
    write_json(transcript_path, payload)
    job.data["artifacts"]["transcript"] = "transcript.json"
    job.stage(
        "transcribe",
        "done",
        model=model,
        language=lang,
        segments=len(payload.get("segments", [])),
        words=len(payload.get("words", [])),
    )
    return payload
