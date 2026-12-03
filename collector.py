"""
Hattan's Automated Environmental Science Collector (v1.0)
-------------------------------------------------------
Fetches official RSS/Atom feeds from trusted environmental science sources,
scores articles against Hattan's focus topics (desertification, drought,
and reforestation), and builds a clean Markdown weekly reading digest.

Uses only the Python 3 standard library—no extra pip packages required!
"""

from __future__ import annotations

import argparse
import gzip
import html
import json
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

USER_AGENT = "HattanEcoDigestBot/1.0 (+https://hattanlu.com; educational student project)"
REQUEST_TIMEOUT_SECONDS = 15


@dataclass
class Article:
    title: str
    url: str
    source: str
    published: str
    summary: str
    score: int = 0
    matched_topics: list[str] = field(default_factory=list)
    matched_keywords: list[str] = field(default_factory=list)


def load_config(config_path: Path) -> dict[str, Any]:
    """Load feeds and topic keywords from sources.json."""
    with config_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def clean_html(raw_text: str) -> str:
    """Remove HTML tags, decode HTML entities, and collapse extra whitespace."""
    if not raw_text:
        return ""
    unescaped = html.unescape(raw_text)
    without_tags = re.sub(r"<[^>]+>", " ", unescaped)
    normalized = re.sub(r"\s+", " ", without_tags).strip()
    return normalized


def truncate_text(text: str, max_length: int = 260) -> str:
    """Keep article summaries crisp and readable."""
    if len(text) <= max_length:
        return text
    cutoff = text[:max_length].rsplit(" ", 1)[0]
    return f"{cutoff}..."


def normalize_date(raw_date: str) -> str:
    """Convert RSS/Atom date strings into YYYY-MM-DD when possible."""
    if not raw_date:
        return "Unknown date"

    raw_date = raw_date.strip()
    # Try standard RSS RFC-2822 format (e.g., "Wed, 02 Dec 2026 14:00:00 GMT")
    try:
        dt = parsedate_to_datetime(raw_date)
        return dt.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        pass

    # Try ISO-8601 format used by Atom feeds (e.g., "2026-12-02T14:00:00Z")
    try:
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return raw_date[:16]


def fetch_feed_bytes(url: str) -> bytes:
    """Download raw XML bytes from an RSS/Atom feed with a polite User-Agent."""
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
        },
    )
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return response.read()


def _find_child_text(element: ET.Element, tag_names: tuple[str, ...]) -> str:
    """Find the first matching child tag, ignoring XML namespaces."""
    for child in element:
        local_name = child.tag.split("}")[-1].lower()
        if local_name in tag_names and child.text:
            return child.text.strip()
    return ""


def _find_atom_link(entry: ET.Element) -> str:
    """Extract href from an Atom <link> element."""
    for child in entry:
        local_name = child.tag.split("}")[-1].lower()
        if local_name == "link":
            href = child.attrib.get("href", "").strip()
            if href:
                return href
            if child.text and child.text.strip():
                return child.text.strip()
    return ""


def sanitize_xml(xml_bytes: bytes) -> bytes:
    """Handle gzip-compressed feeds and fix minor real-world XML issues."""
    if xml_bytes.startswith(b"\x1f\x8b"):
        xml_bytes = gzip.decompress(xml_bytes)
    xml_text = xml_bytes.decode("utf-8-sig", errors="replace").lstrip()
    fixed_text = re.sub(r'"(xmlns(?::[a-zA-Z0-9_-]+)?=)', r'" \1', xml_text)
    return fixed_text.encode("utf-8")


def parse_feed(xml_bytes: bytes, source_name: str) -> list[Article]:
    """Parse either an RSS 2.0 or Atom XML feed into a list of Article objects."""
    root = ET.fromstring(sanitize_xml(xml_bytes))
    articles: list[Article] = []

    # Check for RSS <item> elements first
    items = [el for el in root.iter() if el.tag.split("}")[-1].lower() == "item"]
    if items:
        for item in items:
            title = clean_html(_find_child_text(item, ("title",)))
            url = _find_child_text(item, ("link", "guid"))
            summary = truncate_text(
                clean_html(_find_child_text(item, ("description", "summary", "encoded")))
            )
            published = normalize_date(
                _find_child_text(item, ("pubdate", "date", "published", "updated"))
            )
            if title and url:
                articles.append(
                    Article(
                        title=title,
                        url=url,
                        source=source_name,
                        published=published,
                        summary=summary,
                    )
                )
        return articles

    # Fallback: Atom <entry> elements
    entries = [el for el in root.iter() if el.tag.split("}")[-1].lower() == "entry"]
    for entry in entries:
        title = clean_html(_find_child_text(entry, ("title",)))
        url = _find_atom_link(entry)
        summary = truncate_text(
            clean_html(_find_child_text(entry, ("summary", "content")))
        )
        published = normalize_date(
            _find_child_text(entry, ("published", "updated"))
        )
        if title and url:
            articles.append(
                Article(
                    title=title,
                    url=url,
                    source=source_name,
                    published=published,
                    summary=summary,
                )
            )
    return articles


def score_article(article: Article, topics: dict[str, list[str]]) -> Article:
    """
    Score how relevant an article is to Hattan's topics.
    Title matches earn 2 points; summary matches earn 1 point.
    """
    title_lower = article.title.lower()
    summary_lower = article.summary.lower()

    score = 0
    matched_topics: list[str] = []
    matched_keywords: list[str] = []

    for topic_name, keywords in topics.items():
        topic_hit = False
        for keyword in keywords:
            pattern = rf"\b{re.escape(keyword.lower())}\b"
            in_title = bool(re.search(pattern, title_lower))
            in_summary = bool(re.search(pattern, summary_lower))
            if in_title or in_summary:
                topic_hit = True
                if keyword not in matched_keywords:
                    matched_keywords.append(keyword)
                score += 2 if in_title else 1
        if topic_hit:
            matched_topics.append(topic_name)

    article.score = score
    article.matched_topics = matched_topics
    article.matched_keywords = matched_keywords
    return article


def load_seen_urls(history_path: Path) -> set[str]:
    """Load URLs already included in previous digests."""
    if not history_path.exists():
        return set()
    try:
        with history_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
            return set(data.get("seen_urls", []))
    except (json.JSONDecodeError, OSError):
        return set()


def save_seen_urls(history_path: Path, seen_urls: set[str]) -> None:
    """Save seen URLs so future weekly runs avoid repeating old stories."""
    history_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seen_urls": sorted(seen_urls),
    }
    with history_path.open("w", encoding="utf-8") as file:
        json.dump(payload, file, indent=2)


def build_json_payload(
    digest_title: str,
    run_date: str,
    matched_articles: list[Article],
    bonus_articles: list[Article],
    stats: dict[str, Any],
    topics: dict[str, list[str]],
) -> dict[str, Any]:
    """Build a structured JSON object so websites (Blogger / Google Sites) can display the digest."""
    def serialize(article: Article) -> dict[str, Any]:
        return {
            "title": article.title,
            "url": article.url,
            "source": article.source,
            "published": article.published,
            "summary": article.summary,
            "score": article.score,
            "topics": article.matched_topics,
            "keywords": article.matched_keywords[:5],
        }

    return {
        "title": digest_title,
        "updated_date": run_date,
        "focus_topics": list(topics.keys()),
        "stats": {
            "feeds_succeeded": stats["feeds_succeeded"],
            "feeds_total": stats["feeds_total"],
            "total_scanned": stats["total_scanned"],
            "matched_count": len(matched_articles),
        },
        "top_matches": [serialize(a) for a in matched_articles],
        "bonus_highlights": [serialize(a) for a in bonus_articles],
    }


def build_markdown_digest(
    digest_title: str,
    run_date: str,
    matched_articles: list[Article],
    bonus_articles: list[Article],
    stats: dict[str, Any],
) -> str:
    """Render a clean, Blogger-friendly Markdown reading digest."""
    lines: list[str] = [
        f"# {digest_title} ({run_date})",
        "",
        f"> **Focus Topics:** Desertification & Drylands · Drought & Water · Reforestation & Land Restoration",
        "",
        "## Run Summary",
        f"- **Feeds checked:** {stats['feeds_succeeded']} / {stats['feeds_total']} succeeded",
        f"- **Articles scanned:** {stats['total_scanned']} ({stats['new_articles']} new)",
        f"- **Topic matches found:** {len(matched_articles)}",
        "",
    ]

    if stats["feed_errors"]:
        lines.append("### Feed Notes (Skipped Due to Network/Source Error)")
        for err in stats["feed_errors"]:
            lines.append(f"- {err}")
        lines.append("")

    lines.append("## Top Matches for Your Research")
    lines.append("")

    if not matched_articles:
        lines.append(
            "_No new articles directly matched your desertification/drought/reforestation "
            "keywords in this run. Check the Bonus Climate Highlights below or run with `--all`!_"
        )
        lines.append("")
    else:
        for index, article in enumerate(matched_articles, start=1):
            topics_str = ", ".join(article.matched_topics)
            keywords_str = ", ".join(f"`{kw}`" for kw in article.matched_keywords[:5])
            lines.extend(
                [
                    f"### {index}. [{article.title}]({article.url})",
                    f"- **Source:** {article.source} | **Published:** {article.published} | **Relevance Score:** {article.score}",
                    f"- **Topics:** {topics_str} ({keywords_str})",
                    f"- **Summary:** {article.summary or '_No summary provided by feed._'}",
                    "",
                ]
            )

    if bonus_articles:
        lines.append("## Bonus Climate & Earth Science Highlights")
        lines.append("")
        for article in bonus_articles:
            lines.extend(
                [
                    f"- **[{article.title}]({article.url})** — *{article.source}* ({article.published})",
                    f"  {article.summary or ''}".rstrip(),
                ]
            )
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "## Hattan's Notes & Reflections (Write in Your Own Words!)",
            "- **Most interesting article this week:** ",
            "- **How this connects to my Climate Model / Wuhai research:** ",
            "- **One question I want to investigate next:** ",
            "",
        ]
    )

    return "\n".join(lines)


def run_collector(
    config_path: Path,
    output_dir: Path,
    history_path: Path,
    include_seen: bool = False,
    dry_run: bool = False,
) -> Path | None:
    """Main pipeline: load config -> fetch feeds -> score -> write Markdown digest."""
    config = load_config(config_path)
    feeds = config.get("feeds", [])
    topics = config.get("topics", {})
    max_top = int(config.get("max_top_articles", 12))
    max_bonus = int(config.get("max_bonus_articles", 5))
    digest_title = config.get("digest_title", "Weekly Environmental Science Digest")

    seen_urls = set() if include_seen else load_seen_urls(history_path)

    all_articles: list[Article] = []
    feed_errors: list[str] = []
    feeds_succeeded = 0

    for feed in feeds:
        name = feed["name"]
        url = feed["url"]
        print(f"Fetching: {name} ...")
        try:
            raw_xml = fetch_feed_bytes(url)
            parsed = parse_feed(raw_xml, source_name=name)
            all_articles.extend(parsed)
            feeds_succeeded += 1
            print(f"  -> Found {len(parsed)} articles")
        except (urllib.error.URLError, ET.ParseError, TimeoutError, OSError) as exc:
            error_msg = f"{name} ({url}): {exc}"
            feed_errors.append(error_msg)
            print(f"  -> Skipped ({exc})")

    # Deduplicate by URL and optionally filter out previously seen articles
    unique_articles: list[Article] = []
    batch_urls: set[str] = set()
    for article in all_articles:
        if article.url in batch_urls:
            continue
        batch_urls.add(article.url)
        if not include_seen and article.url in seen_urls:
            continue
        unique_articles.append(score_article(article, topics))

    matched = sorted(
        [a for a in unique_articles if a.score > 0],
        key=lambda a: (a.score, a.published),
        reverse=True,
    )[:max_top]

    bonus = sorted(
        [a for a in unique_articles if a.score == 0],
        key=lambda a: a.published,
        reverse=True,
    )[:max_bonus]

    run_date = datetime.now().strftime("%Y-%m-%d")
    stats = {
        "feeds_total": len(feeds),
        "feeds_succeeded": feeds_succeeded,
        "total_scanned": len(all_articles),
        "new_articles": len(unique_articles),
        "feed_errors": feed_errors,
    }

    markdown = build_markdown_digest(
        digest_title=digest_title,
        run_date=run_date,
        matched_articles=matched,
        bonus_articles=bonus,
        stats=stats,
    )

    if dry_run:
        print("\n--- DRY RUN PREVIEW ---\n")
        print(markdown)
        return None

    if not include_seen and not matched and not bonus:
        print("\nNo new articles since the last run—keeping existing digest untouched.")
        return None

    output_dir.mkdir(parents=True, exist_ok=True)
    dated_file = output_dir / f"{run_date}_eco_digest.md"
    latest_file = output_dir / "LATEST_DIGEST.md"
    latest_json_file = output_dir / "latest.json"

    json_payload = build_json_payload(
        digest_title=digest_title,
        run_date=run_date,
        matched_articles=matched,
        bonus_articles=bonus,
        stats=stats,
        topics=topics,
    )

    dated_file.write_text(markdown, encoding="utf-8")
    latest_file.write_text(markdown, encoding="utf-8")
    latest_json_file.write_text(
        json.dumps(json_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    # Save all newly scanned article URLs into history so future runs only show truly new stories
    updated_seen = load_seen_urls(history_path)
    for article in unique_articles:
        updated_seen.add(article.url)
    save_seen_urls(history_path, updated_seen)

    print(f"\nSaved digest to: {dated_file}")
    print(f"Updated latest:  {latest_file}")
    print(f"Updated JSON:    {latest_json_file}")
    return dated_file


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect environmental science articles and build a weekly Markdown digest."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path(__file__).parent / "sources.json",
        help="Path to sources.json config file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).parent / "digests",
        help="Folder where Markdown digests are saved.",
    )
    parser.add_argument(
        "--history",
        type=Path,
        default=Path(__file__).parent / "data" / "seen_urls.json",
        help="Path to JSON file tracking previously collected article URLs.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="include_seen",
        help="Include articles even if they appeared in an earlier digest.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the digest to the terminal without writing files.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    run_collector(
        config_path=args.config,
        output_dir=args.output_dir,
        history_path=args.history,
        include_seen=args.include_seen,
        dry_run=args.dry_run,
    )
