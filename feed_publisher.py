"""RSS 2.0 feed management for article-to-podcast pipeline."""

import logging
import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime

from config import Config

ITUNES_NS = "http://www.itunes.com/dtds/podcast-1.0.dtd"
FEED_FILENAME = "feed.xml"

# Register the itunes prefix so ET serialises itunes:xxx tags correctly.
ET.register_namespace("itunes", ITUNES_NS)


@dataclass
class Episode:
    title: str
    mp3_filename: str       # basename only, e.g. 20250101-120000-my-article.mp3
    mp3_size_bytes: int
    duration_seconds: int
    pub_date: datetime
    guid: str               # UUID4, stable per episode


def _format_duration(seconds: int) -> str:
    """Format duration as HH:MM:SS."""
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def _format_pub_date(dt: datetime) -> str:
    """Format datetime as RFC 2822, e.g. 'Mon, 01 Jan 2025 12:00:00 +0000'."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return format_datetime(dt, usegmt=False)


def _parse_pub_date(date_str: str) -> datetime:
    """Parse RFC 2822 date string back to datetime."""
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(date_str)
    except Exception:
        return datetime.min.replace(tzinfo=timezone.utc)


def create_feed(config: Config) -> ET.Element:
    """Build a valid RSS 2.0 XML root element with iTunes namespace."""
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = config.feed_title
    ET.SubElement(channel, "link").text = config.feed_url
    ET.SubElement(channel, "description").text = config.feed_description
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}explicit").text = "no"
    ET.SubElement(channel, f"{{{ITUNES_NS}}}type").text = "episodic"
    return rss


def _load_or_create_feed(feed_path: str, config: Config) -> ET.Element:
    """Return the root <rss> element, reinitialising if missing/malformed."""
    if os.path.exists(feed_path):
        try:
            tree = ET.parse(feed_path)
            rss = tree.getroot()
            if rss.tag != "rss" or rss.find("channel") is None:
                raise ValueError("Missing <rss> or <channel> element")
            return rss
        except Exception as exc:
            logging.warning("Reinitializing feed.xml: %s", exc)

    return create_feed(config)


def add_episode(episode: Episode, config: Config) -> None:
    """Load existing feed.xml (or create new), prepend episode, enforce limits, write."""
    feed_path = os.path.join(config.output_directory, FEED_FILENAME)

    rss = _load_or_create_feed(feed_path, config)
    channel = rss.find("channel")

    # Build enclosure URL — always use configured base URL, never local path
    enclosure_url = f"{config.feed_url.rstrip('/')}/{episode.mp3_filename}"

    # Build new <item>
    item = ET.Element("item")
    ET.SubElement(item, "title").text = episode.title
    ET.SubElement(item, "enclosure", {
        "url": enclosure_url,
        "length": str(episode.mp3_size_bytes),
        "type": "audio/mpeg",
    })
    ET.SubElement(item, "pubDate").text = _format_pub_date(episode.pub_date)
    guid_el = ET.SubElement(item, "guid")
    guid_el.text = episode.guid
    guid_el.set("isPermaLink", "false")
    ET.SubElement(item, f"{{{ITUNES_NS}}}duration").text = _format_duration(
        episode.duration_seconds
    )

    # Collect existing items, remove from channel, prepend new one
    existing_items = channel.findall("item")
    for old_item in existing_items:
        channel.remove(old_item)

    all_items = [item] + existing_items

    # Sort all items by pubDate descending (newest first)
    def _item_date(el: ET.Element) -> datetime:
        pd = el.findtext("pubDate") or ""
        return _parse_pub_date(pd)

    all_items.sort(key=_item_date, reverse=True)

    # Enforce max_episodes — remove oldest beyond limit (do NOT delete MP3 files)
    all_items = all_items[: config.max_episodes]

    # Re-append items to channel
    for it in all_items:
        channel.append(it)

    # Write feed.xml
    os.makedirs(config.output_directory, exist_ok=True)
    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tree.write(feed_path, encoding="UTF-8", xml_declaration=True)
    logging.info("feed.xml updated: %d item(s) -> %s", len(all_items), feed_path)
