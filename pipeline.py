"""Main orchestrator for the article-to-podcast pipeline.

Entry points:
  python3 pipeline.py                    # process inbox file
  python3 pipeline.py --url <url>        # process single URL
  python3 pipeline.py --text-file <path> # read text from file, bypass extraction
  python3 pipeline.py --text-file <path> --title <title>  # with explicit title
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Optional

# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------
LOG_PATH = os.path.expanduser("~/article-to-podcast/pipeline.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)

_file_handler = logging.FileHandler(LOG_PATH)
_file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
logging.getLogger().addHandler(_file_handler)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Local imports
# ---------------------------------------------------------------------------
_PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_DIR not in sys.path:
    sys.path.insert(0, _PROJECT_DIR)

from config import Config, ConfigError, load_config  # noqa: E402
from deployer import deploy  # noqa: E402
from extractor import extract  # noqa: E402
from feed_publisher import Episode, add_episode  # noqa: E402
from synthesizer import SynthesisResult, synthesize  # noqa: E402
from voice_resolver import resolve  # noqa: E402


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Entry:
    raw: str
    entry_type: Literal["url", "text"]
    url: Optional[str]
    text: Optional[str]
    line_number: int
    title: Optional[str]  # extracted from TITLE: prefix if present


@dataclass
class Result:
    entry: Entry
    success: bool
    episode_title: Optional[str]
    mp3_filename: Optional[str]
    error_stage: Optional[str]   # 'extraction' | 'synthesis' | 'feed' | 'deploy'
    error_message: Optional[str]
    timestamp: datetime


# ---------------------------------------------------------------------------
# Inbox parsing
# ---------------------------------------------------------------------------

def _is_url(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("http://") or stripped.startswith("https://")


def _is_status_line(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("\u2705") or stripped.startswith("\u274c")


def parse_inbox(config: Config) -> list:
    """Read config.inbox_file and return a list of pending Entry objects."""
    inbox_path = os.path.expanduser(config.inbox_file)

    if not os.path.exists(inbox_path):
        inbox_dir = os.path.dirname(inbox_path)
        if inbox_dir:
            os.makedirs(inbox_dir, exist_ok=True)
        with open(inbox_path, "w") as f:
            f.write("")
        logger.info("Created inbox file at %s", inbox_path)

    with open(inbox_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    entries = []
    i = 0
    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()
        line_number = i + 1

        if not stripped:
            i += 1
            continue

        if _is_status_line(stripped):
            i += 1
            continue

        if _is_url(stripped):
            entries.append(Entry(
                raw=stripped,
                entry_type="url",
                url=stripped,
                text=None,
                line_number=line_number,
                title=None,
            ))
            i += 1
            continue

        # Text block — accumulate until blank line or status line
        block_lines = []
        block_start = line_number
        while i < len(lines):
            raw_line = lines[i]
            stripped_line = raw_line.strip()
            if not stripped_line or _is_status_line(stripped_line):
                i += 1
                break
            block_lines.append(stripped_line)
            i += 1

        if not block_lines:
            continue

        title = None
        text_lines = block_lines

        if block_lines[0].startswith("TITLE:"):
            title = block_lines[0][len("TITLE:"):].strip() or None
            text_lines = block_lines[1:]

        text_body = "\n".join(text_lines).strip()
        if not text_body:
            continue

        entries.append(Entry(
            raw="\n".join(block_lines),
            entry_type="text",
            url=None,
            text=text_body,
            line_number=block_start,
            title=title,
        ))

    return entries


# ---------------------------------------------------------------------------
# Per-entry processing
# ---------------------------------------------------------------------------

def process_entry(entry: Entry, config: Config) -> Result:
    """Run the full pipeline for a single entry."""
    now = datetime.now()

    # Step 1: Text acquisition
    if entry.entry_type == "url":
        logger.info("Extracting URL: %s", entry.url)
        extraction = extract(entry.url)
        if not extraction.success:
            logger.error("Extraction failed for %s: %s", entry.url, extraction.error)
            return Result(
                entry=entry,
                success=False,
                episode_title=None,
                mp3_filename=None,
                error_stage="extraction",
                error_message=extraction.error,
                timestamp=now,
            )
        text = extraction.text
        extracted_title = extraction.title
    else:
        text = entry.text
        extracted_title = None

    # Step 2: Resolve voice
    voice = resolve(entry.url, config)

    # Step 3: Determine episode title
    if entry.title:
        episode_title = entry.title
    elif entry.entry_type == "url" and extracted_title:
        episode_title = extracted_title
    else:
        episode_title = f"Untitled Article {now.strftime('%Y%m%d-%H%M%S')}"

    # Step 4: Synthesize
    logger.info("Synthesizing: %r (voice=%s)", episode_title, voice)
    synth_result = synthesize(text, episode_title, voice, config)
    if not synth_result.success:
        logger.error("Synthesis failed for %r: %s", episode_title, synth_result.error)
        return Result(
            entry=entry,
            success=False,
            episode_title=episode_title,
            mp3_filename=None,
            error_stage="synthesis",
            error_message=synth_result.error,
            timestamp=now,
        )

    mp3_path = synth_result.mp3_path
    mp3_filename = os.path.basename(mp3_path)

    # Step 5: Update RSS feed
    try:
        mp3_size = os.path.getsize(mp3_path)
        episode = Episode(
            title=episode_title,
            mp3_filename=mp3_filename,
            mp3_size_bytes=mp3_size,
            duration_seconds=int(synth_result.duration_seconds),
            pub_date=now,
            guid=str(uuid.uuid4()),
        )
        add_episode(episode, config)
    except Exception as exc:
        logger.error("Feed update failed for %r: %s", episode_title, exc)
        return Result(
            entry=entry,
            success=False,
            episode_title=episode_title,
            mp3_filename=mp3_filename,
            error_stage="feed",
            error_message=str(exc),
            timestamp=now,
        )

    # Step 6: Deploy
    deploy_result = deploy(config)
    if not deploy_result.success:
        logger.error("Deploy failed for %r: %s", episode_title, deploy_result.stderr)
        return Result(
            entry=entry,
            success=False,
            episode_title=episode_title,
            mp3_filename=mp3_filename,
            error_stage="deploy",
            error_message=deploy_result.stderr,
            timestamp=now,
        )

    logger.info("Pipeline complete for %r -> %s", episode_title, mp3_filename)
    return Result(
        entry=entry,
        success=True,
        episode_title=episode_title,
        mp3_filename=mp3_filename,
        error_stage=None,
        error_message=None,
        timestamp=now,
    )


# ---------------------------------------------------------------------------
# Status writing
# ---------------------------------------------------------------------------

def write_status(entry: Entry, result: Result, config: Config) -> None:
    """Append one status line to the inbox file and a structured log line."""
    ts = result.timestamp.strftime("%Y-%m-%d %H:%M")
    inbox_path = os.path.expanduser(config.inbox_file)

    if result.success:
        status_line = f'\u2705 {ts} \u2014 "{result.episode_title}" \u2192 {result.mp3_filename}\n'
        log_line = (
            f"{result.timestamp.isoformat()} | "
            f"{'URL' if entry.entry_type == 'url' else 'TEXT'} | "
            f"{entry.url or (entry.text or '')[:80]} | "
            f"pipeline | SUCCESS | {result.mp3_filename}"
        )
    else:
        source = entry.url if entry.entry_type == "url" else (entry.text or "")[:80]
        status_line = (
            f"\u274c {ts} \u2014 {source} \u2192 "
            f"FAILED at {result.error_stage}: {result.error_message}\n"
        )
        log_line = (
            f"{result.timestamp.isoformat()} | "
            f"{'URL' if entry.entry_type == 'url' else 'TEXT'} | "
            f"{source} | "
            f"{result.error_stage} | FAILED | {result.error_message}"
        )

    try:
        with open(inbox_path, "a", encoding="utf-8") as f:
            f.write(status_line)
    except Exception as exc:
        logger.warning("Could not write status to inbox file: %s", exc)

    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(log_line + "\n")
    except Exception as exc:
        logger.warning("Could not write to pipeline.log: %s", exc)


# ---------------------------------------------------------------------------
# CLI / main
# ---------------------------------------------------------------------------

def _build_entry_from_url(url: str) -> Entry:
    return Entry(raw=url, entry_type="url", url=url, text=None, line_number=0, title=None)


def _build_entry_from_text(text: str, title) -> Entry:
    return Entry(raw=text[:80], entry_type="text", url=None, text=text, line_number=0, title=title)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert articles to podcast episodes.")
    parser.add_argument("--url", metavar="URL", help="Process a single URL")
    parser.add_argument("--text-file", metavar="PATH", help="Read article text from file, bypass extraction")
    parser.add_argument("--title", metavar="TITLE", help="Override episode title (used with --text-file)")
    args = parser.parse_args()

    try:
        config = load_config()
    except ConfigError as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except Exception as exc:
        logger.error("Failed to load config: %s", exc)
        return 2

    entries = []

    if args.url:
        entries = [_build_entry_from_url(args.url)]

    elif args.text_file:
        text_path = os.path.expanduser(args.text_file)
        if not os.path.exists(text_path):
            logger.error("--text-file not found: %s", text_path)
            return 2
        try:
            with open(text_path, "r", encoding="utf-8") as f:
                text_content = f.read()
        except OSError as exc:
            logger.error("--text-file unreadable: %s", exc)
            return 2

        if len(text_content) < 200:
            logger.error("text too short: %d chars (minimum 200)", len(text_content))
            return 1

        entries = [_build_entry_from_text(text_content, args.title or None)]

    else:
        try:
            entries = parse_inbox(config)
        except Exception as exc:
            logger.error("Failed to parse inbox: %s", exc)
            return 2

        if not entries:
            logger.info("No pending entries in inbox.")
            return 0

    any_failed = False
    for entry in entries:
        result = process_entry(entry, config)
        write_status(entry, result, config)
        if result.success:
            print(f"Episode added: {result.episode_title}")
        else:
            any_failed = True

    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
