"""
Unit tests for collector.py (no internet required!).
Run with: python -m unittest test_collector.py -v
"""

import gzip
import unittest

from collector import (
    Article,
    build_json_payload,
    build_markdown_digest,
    clean_html,
    normalize_date,
    parse_feed,
    score_article,
)

SAMPLE_RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Sample Science Feed</title>
    <item>
      <title>Reforestation Slows Desertification in Northern Drylands</title>
      <link>https://example.org/reforestation-drylands</link>
      <description>&lt;p&gt;New &lt;b&gt;tree planting&lt;/b&gt; projects reduce drought risk.&lt;/p&gt;</description>
      <pubDate>Wed, 02 Dec 2026 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>New Telescope Observes Distant Exoplanet</title>
      <link>https://example.org/exoplanet</link>
      <description>Astronomers discover a rocky world far away.</description>
      <pubDate>Tue, 01 Dec 2026 09:30:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


class TestEcoCollector(unittest.TestCase):
    def test_clean_html_strips_tags_and_entities(self) -> None:
        cleaned = clean_html("<p>Drought &amp; <b>soil</b>   health</p>")
        self.assertEqual(cleaned, "Drought & soil health")

    def test_normalize_date_handles_rss_and_iso(self) -> None:
        self.assertEqual(normalize_date("Wed, 02 Dec 2026 12:00:00 GMT"), "2026-12-02")
        self.assertEqual(normalize_date("2026-11-24T15:30:00Z"), "2026-11-24")

    def test_parse_rss_feed(self) -> None:
        articles = parse_feed(SAMPLE_RSS, source_name="Sample Science")
        self.assertEqual(len(articles), 2)
        self.assertEqual(articles[0].published, "2026-12-02")
        self.assertEqual(articles[0].summary, "New tree planting projects reduce drought risk.")

    def test_parse_rss_handles_missing_space_before_xmlns(self) -> None:
        malformed = b'\xef\xbb\xbf\n<?xml version="1.0" encoding="UTF-8"?>\n' + b"""<rss version="2.0" xmlns:apod="https://example.org/a/"xmlns:media="https://example.org/m/">
  <channel>
    <item>
      <title>Satellite Tracks Desertification</title>
      <link>https://example.org/sat</link>
      <description>Earth observation update.</description>
    </item>
  </channel>
</rss>"""
        articles = parse_feed(malformed, source_name="NASA Test")
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].title, "Satellite Tracks Desertification")

    def test_parse_rss_handles_gzip_compressed_feed(self) -> None:
        compressed = gzip.compress(SAMPLE_RSS)
        articles = parse_feed(compressed, source_name="Gzip Source")
        self.assertEqual(len(articles), 2)
        self.assertEqual(articles[0].source, "Gzip Source")

    def test_score_article_matches_topics_and_weights_title_higher(self) -> None:
        topics = {
            "Desertification & Drylands": ["desertification", "drylands"],
            "Drought & Water": ["drought"],
            "Reforestation & Land Restoration": ["reforestation", "tree planting"],
        }
        articles = parse_feed(SAMPLE_RSS, source_name="Sample Science")

        eco_article = score_article(articles[0], topics)
        space_article = score_article(articles[1], topics)

        # Title matches: desertification (2), drylands (2), reforestation (2)
        # Summary matches: drought (1), tree planting (1) -> total = 8
        self.assertEqual(eco_article.score, 8)
        self.assertEqual(len(eco_article.matched_topics), 3)
        self.assertEqual(space_article.score, 0)
        self.assertEqual(space_article.matched_topics, [])

    def test_build_markdown_digest_contains_key_sections(self) -> None:
        article = Article(
            title="Stopping Sandstorms with Grasses",
            url="https://example.org/sandstorms",
            source="Test Source",
            published="2026-12-02",
            summary="Case study on stabilizing dry soil.",
            score=4,
            matched_topics=["Desertification & Drylands"],
            matched_keywords=["sandstorm", "soil"],
        )
        md = build_markdown_digest(
            digest_title="Hattan's Weekly Environmental Science Digest",
            run_date="2026-12-03",
            matched_articles=[article],
            bonus_articles=[],
            stats={
                "feeds_total": 1,
                "feeds_succeeded": 1,
                "total_scanned": 5,
                "new_articles": 1,
                "feed_errors": [],
            },
        )
        self.assertIn("# Hattan's Weekly Environmental Science Digest (2026-12-03)", md)
        self.assertIn("Stopping Sandstorms with Grasses", md)
        self.assertIn("Hattan's Notes & Reflections", md)

    def test_build_json_payload_formats_articles_for_website(self) -> None:
        article = Article(
            title="Reforestation in Drylands",
            url="https://example.org/reforest",
            source="NASA Earth Observatory",
            published="2026-12-03",
            summary="New satellite data shows vegetation recovery.",
            score=4,
            matched_topics=["Reforestation & Land Restoration"],
            matched_keywords=["reforestation", "drylands"],
        )
        payload = build_json_payload(
            digest_title="Hattan's Weekly Environmental Science Digest",
            run_date="2026-12-03",
            matched_articles=[article],
            bonus_articles=[],
            stats={"feeds_total": 4, "feeds_succeeded": 4, "total_scanned": 100},
            topics={"Reforestation & Land Restoration": ["reforestation"]},
        )
        self.assertEqual(payload["updated_date"], "2026-12-03")
        self.assertEqual(payload["stats"]["matched_count"], 1)
        self.assertEqual(payload["top_matches"][0]["title"], "Reforestation in Drylands")
        self.assertEqual(payload["top_matches"][0]["keywords"], ["reforestation", "drylands"])


if __name__ == "__main__":
    unittest.main()
