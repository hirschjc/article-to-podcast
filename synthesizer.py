"""Audio synthesis for article-to-podcast pipeline.

Wraps the Kokoro-82M TTS model via KPipeline (same infrastructure used by
~/.kiro/skills/create-podcast/references/generate_podcast.py).
"""

from __future__ import annotations

import io
import logging
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import numpy as np
import soundfile as sf

# Add the create-podcast skill directory to sys.path so we can import kokoro
# the same way generate_podcast.py does.
_KOKORO_SKILL_PATH = os.path.expanduser("~/.kiro/skills/create-podcast/references")
if _KOKORO_SKILL_PATH not in sys.path:
    sys.path.insert(0, _KOKORO_SKILL_PATH)

SAMPLE_RATE = 24000  # Kokoro-82M native sample rate


@dataclass
class SynthesisResult:
    mp3_path: Optional[str]
    duration_seconds: float
    success: bool
    error: Optional[str]


def chunk_text(text: str, max_chars: int = 500) -> list:
    """Split text at sentence boundaries without splitting mid-sentence.

    Splits at ". ", "! ", "? " boundaries.  Single sentences that exceed
    max_chars pass through as-is.  Concatenating all returned chunks
    reproduces the original text exactly.
    """
    if not text:
        return []

    # re.split with a capturing group keeps the space in the result list:
    # ["sent", " ", "sent", " ", ...]
    parts = re.split(r"(?<=[.!?])( )", text)

    sentences = []
    i = 0
    while i < len(parts):
        sentence = parts[i]
        if i + 1 < len(parts) and parts[i + 1] == " ":
            sentence += " "
            i += 2
        else:
            i += 1
        if sentence:
            sentences.append(sentence)

    # Greedily pack sentences into chunks up to max_chars.
    chunks = []
    current = ""
    for sentence in sentences:
        if not current:
            current = sentence
        elif len(current) + len(sentence) <= max_chars:
            current += sentence
        else:
            chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)

    return chunks


def build_filename(title: str, timestamp: datetime) -> str:
    """Return YYYYMMDD-HHMMSS-{slug}.mp3.

    slug: title lowercased, spaces->hyphens, non-alphanumeric (except hyphens)
    stripped.  Falls back to "untitled" if slug is empty after stripping.
    """
    date_part = timestamp.strftime("%Y%m%d-%H%M%S")
    slug = title.lower()
    slug = slug.replace(" ", "-")
    slug = re.sub(r"[^a-z0-9-]", "", slug)
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")
    if not slug:
        slug = "untitled"
    return f"{date_part}-{slug}.mp3"


def synthesize(text: str, title: str, voice: str, config) -> SynthesisResult:
    """Convert text to a single MP3 file using Kokoro-82M.

    Steps:
    1. Detect device (MPS on Apple Silicon, else CPU).
    2. Chunk text at sentence boundaries.
    3. Synthesise each chunk with KPipeline.
    4. Concatenate audio and write a single MP3.
    5. Return SynthesisResult with path and duration.

    On any chunk failure: log chunk index + error, return failure, write NO
    partial MP3.
    """
    import platform
    if platform.system() == "Darwin":
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    # HF_HUB_OFFLINE removed — allow model download on first run

    # Detect device
    try:
        import torch
        device = "mps" if torch.backends.mps.is_available() else "cpu"
    except Exception:
        device = "cpu"

    logging.info("synthesize: device=%s voice=%s title=%r", device, voice, title)

    # Import KPipeline (same library used by generate_podcast.py)
    try:
        from kokoro import KPipeline
    except ImportError as exc:
        msg = f"Failed to import kokoro: {exc}"
        logging.error(msg)
        return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Chunk the text
    chunks = chunk_text(text)
    if not chunks:
        msg = "No text chunks to synthesise"
        logging.error(msg)
        return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Initialise pipeline
    try:
        pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    except Exception as exc:
        msg = f"Failed to initialise KPipeline: {exc}"
        logging.error(msg)
        return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Synthesise each chunk
    audio_chunks = []
    for idx, chunk in enumerate(chunks):
        try:
            chunk_audio = []
            for _, _, audio in pipeline(chunk, voice=voice):
                chunk_audio.append(audio)
            if chunk_audio:
                audio_chunks.append(np.concatenate(chunk_audio))
            else:
                raise ValueError("KPipeline returned no audio for chunk")
        except Exception as exc:
            msg = f"Chunk {idx} synthesis failed: {exc}"
            logging.error(msg)
            return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Concatenate all chunks
    try:
        full_audio = np.concatenate(audio_chunks)
    except Exception as exc:
        msg = f"Failed to concatenate audio chunks: {exc}"
        logging.error(msg)
        return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Build output path
    timestamp = datetime.now()
    filename = build_filename(title, timestamp)
    output_dir = os.path.expanduser(config.output_directory)
    os.makedirs(output_dir, exist_ok=True)
    mp3_path = os.path.join(output_dir, filename)

    # Write MP3 via pydub
    try:
        from pydub import AudioSegment
        wav_buf = io.BytesIO()
        sf.write(wav_buf, full_audio, SAMPLE_RATE, format="WAV")
        wav_buf.seek(0)
        AudioSegment.from_wav(wav_buf).export(mp3_path, format="mp3", bitrate="192k")
    except Exception as exc:
        msg = f"Failed to write MP3: {exc}"
        logging.error(msg)
        return SynthesisResult(mp3_path=None, duration_seconds=0.0, success=False, error=msg)

    # Calculate duration using mutagen
    duration_seconds = 0.0
    try:
        from mutagen.mp3 import MP3
        audio_info = MP3(mp3_path)
        duration_seconds = audio_info.info.length
    except Exception as exc:
        logging.warning("Could not read duration from MP3 via mutagen: %s", exc)
        duration_seconds = len(full_audio) / SAMPLE_RATE

    logging.info("synthesize: wrote %s (%.1fs)", mp3_path, duration_seconds)
    return SynthesisResult(
        mp3_path=mp3_path,
        duration_seconds=duration_seconds,
        success=True,
        error=None,
    )
