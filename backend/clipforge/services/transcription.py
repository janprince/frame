"""Audio extraction + Whisper transcription.

Uses `faster-whisper` for int8-quantized inference on Apple Silicon.
Returns segments with word-level timestamps, which the captions module
needs for per-word highlighting.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from faster_whisper import WhisperModel

from clipforge.ffmpeg import ffmpeg_path
from clipforge.models import TranscriptSegment, Word

# Lazily-loaded singleton — loading the model takes ~2s even from cache.
_model_cache: dict[str, WhisperModel] = {}


def _get_model(size: str) -> WhisperModel:
    if size not in _model_cache:
        _model_cache[size] = WhisperModel(
            size,
            device="auto",       # Metal/CoreML on Apple Silicon if available
            compute_type="int8", # small footprint, good CPU speed
        )
    return _model_cache[size]


def extract_audio(src: Path, out_wav: Path) -> Path:
    """Pull mono 16kHz WAV from any ffmpeg-readable input."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_path(), "-y", "-i", str(src),
        "-vn", "-ac", "1", "-ar", "16000",
        "-f", "wav", str(out_wav),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        stderr = (e.stderr or b"").decode("utf-8", errors="replace")
        tail = "\n".join(stderr.strip().splitlines()[-8:])
        raise RuntimeError(
            f"ffmpeg audio extract failed (exit {e.returncode})\n{tail}"
        ) from None
    return out_wav


def transcribe(audio_path: Path, model_size: str = "base") -> list[TranscriptSegment]:
    model = _get_model(model_size)
    segments_iter, _info = model.transcribe(
        str(audio_path),
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
    )

    results: list[TranscriptSegment] = []
    for seg in segments_iter:
        words = [
            Word(start=w.start, end=w.end, text=w.word)
            for w in (seg.words or [])
            if w.start is not None and w.end is not None
        ]
        results.append(
            TranscriptSegment(
                start=seg.start,
                end=seg.end,
                text=seg.text.strip(),
                words=words,
            )
        )
    return results
