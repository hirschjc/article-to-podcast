"""Configuration loading and validation for article-to-podcast pipeline."""

import logging
import os
from dataclasses import dataclass, field

import yaml

CONFIG_PATH = os.path.expanduser("~/.config/article-to-podcast/config.yaml")

DEFAULT_CONFIG = {
    "inbox_file": "~/article-to-podcast/inbox.md",
    "output_directory": "~/article-to-podcast/output",
    "tts_voice": "af_heart",
    "feed_title": "My Article Podcast",
    "feed_description": "Articles converted to audio",
    "feed_url": "https://your-netlify-site.netlify.app",
    "netlify_site_name": "your-netlify-site",
    "netlify_site_id": "",
    "max_episodes": 50,
    "voice_map": [
        {"domain": "nytimes.com", "voice": "af_bella"},
        {"domain": "wired.com", "voice": "af_bella"},
        {"domain": "wsj.com", "voice": "af_bella"},
        {"domain": "washingtonpost.com", "voice": "af_bella"},
        {"domain": "theatlantic.com", "voice": "bf_emma"},
        {"domain": "newyorker.com", "voice": "bf_emma"},
        {"domain": "harpers.org", "voice": "bf_emma"},
        {"domain": "nymag.com", "voice": "af_nicole"},
        {"domain": "vox.com", "voice": "af_nicole"},
        {"domain": "slate.com", "voice": "af_nicole"},
        {"domain": "politico.com", "voice": "af_nicole"},
    ],
}

DEFAULT_CONFIG_YAML = """\
inbox_file: ~/article-to-podcast/inbox.md
output_directory: ~/article-to-podcast/output
tts_voice: af_heart
feed_title: My Article Podcast
feed_description: Articles converted to audio
feed_url: https://your-netlify-site.netlify.app
netlify_site_name: your-netlify-site
netlify_site_id: ""
max_episodes: 50
voice_map:
  - domain: nytimes.com
    voice: af_bella
  - domain: wired.com
    voice: af_bella
  - domain: wsj.com
    voice: af_bella
  - domain: washingtonpost.com
    voice: af_bella
  - domain: theatlantic.com
    voice: bf_emma
  - domain: newyorker.com
    voice: bf_emma
  - domain: harpers.org
    voice: bf_emma
  - domain: nymag.com
    voice: af_nicole
  - domain: vox.com
    voice: af_nicole
  - domain: slate.com
    voice: af_nicole
  - domain: politico.com
    voice: af_nicole
"""


class ConfigError(Exception):
    """Raised when a configuration value is invalid."""

    def __init__(self, field_name: str, message: str):
        self.field_name = field_name
        self.message = message
        super().__init__(f"Config error for '{field_name}': {message}")


@dataclass
class Config:
    inbox_file: str
    output_directory: str
    tts_voice: str
    feed_title: str
    feed_description: str
    feed_url: str
    netlify_site_name: str
    netlify_site_id: str = ""
    max_episodes: int = 50
    voice_map: list = field(default_factory=list)


def load_config(config_path: str = CONFIG_PATH) -> Config:
    """Load config from YAML file, creating it with defaults if missing.

    Raises ConfigError if required values are invalid.
    """
    config_path = os.path.expanduser(config_path)

    if not os.path.exists(config_path):
        config_dir = os.path.dirname(config_path)
        os.makedirs(config_dir, exist_ok=True)
        with open(config_path, "w") as f:
            f.write(DEFAULT_CONFIG_YAML)
        logging.info("Created default config at %s", config_path)
        raw = DEFAULT_CONFIG.copy()
    else:
        with open(config_path) as f:
            raw = yaml.safe_load(f) or {}

    # Merge defaults for any missing keys
    for key, value in DEFAULT_CONFIG.items():
        if key not in raw:
            raw[key] = value

    # Expand ~ in path fields
    for path_field in ("inbox_file", "output_directory"):
        if path_field in raw and raw[path_field]:
            raw[path_field] = os.path.expanduser(str(raw[path_field]))

    # Validate feed_url
    if not raw.get("feed_url"):
        raise ConfigError("feed_url", "feed_url is missing or empty")

    # Validate netlify_site_name
    if not raw.get("netlify_site_name"):
        raise ConfigError("netlify_site_name", "netlify_site_name is missing or empty")

    # Validate max_episodes
    max_ep = raw.get("max_episodes")
    if not isinstance(max_ep, int) or isinstance(max_ep, bool) or max_ep <= 0:
        raise ConfigError(
            "max_episodes",
            f"max_episodes must be a positive integer, got {max_ep!r}",
        )

    # Validate / create output_directory
    output_dir = raw.get("output_directory", "")
    if output_dir:
        try:
            os.makedirs(output_dir, exist_ok=True)
        except OSError as exc:
            raise ConfigError(
                "output_directory",
                f"Cannot create output_directory '{output_dir}': {exc}",
            ) from exc

    return Config(
        inbox_file=raw.get("inbox_file", ""),
        output_directory=raw.get("output_directory", ""),
        tts_voice=raw.get("tts_voice", "af_heart"),
        feed_title=raw.get("feed_title", ""),
        feed_description=raw.get("feed_description", ""),
        feed_url=raw.get("feed_url", ""),
        netlify_site_name=raw.get("netlify_site_name", ""),
        netlify_site_id=raw.get("netlify_site_id") or "",
        max_episodes=raw["max_episodes"],
        voice_map=raw.get("voice_map") or [],
    )
