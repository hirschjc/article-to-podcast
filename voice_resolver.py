"""Per-source voice resolution for article-to-podcast pipeline."""
import logging
from typing import Optional
from urllib.parse import urlparse

from config import Config

# Known valid Kokoro voices (American + British English)
KNOWN_KOKORO_VOICES = {
    'af_heart', 'af_bella', 'af_alloy', 'af_aoede', 'af_jessica',
    'af_kore', 'af_nicole', 'af_nova', 'af_river', 'af_sarah', 'af_sky',
    'am_adam', 'am_echo', 'am_eric', 'am_fenrir', 'am_liam', 'am_michael',
    'am_onyx', 'am_puck', 'am_santa',
    'bf_alice', 'bf_emma', 'bf_isabella', 'bf_lily',
    'bm_daniel', 'bm_fable', 'bm_george', 'bm_lewis',
}


def resolve(url: Optional[str], config: Config) -> str:
    """Return the Kokoro voice name to use for the given URL.

    - If url is None (paste-text entry), returns config.tts_voice.
    - Extracts hostname from url and checks each entry in config.voice_map
      in order; returns the first entry whose domain is a substring of hostname.
    - If no match is found, returns config.tts_voice.
    - If the resolved voice is not in KNOWN_KOKORO_VOICES, logs a warning
      and returns config.tts_voice instead.
    """
    if url is None:
        return config.tts_voice

    hostname = urlparse(url).hostname or ''

    for entry in config.voice_map:
        domain = entry.get('domain', '')
        if domain and domain in hostname:
            voice = entry.get('voice', '')
            if voice not in KNOWN_KOKORO_VOICES:
                logging.warning(
                    "Voice '%s' for domain '%s' is not a known Kokoro voice; "
                    "falling back to default",
                    voice,
                    domain,
                )
                return config.tts_voice
            return voice

    return config.tts_voice
