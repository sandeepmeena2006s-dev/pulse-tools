import io
import unittest
from unittest.mock import patch

from scripts import auto_publisher


class TrendFetcherTests(unittest.TestCase):
    def test_reads_rss_titles_and_descriptions(self):
        feed = b"""<?xml version="1.0"?>
        <rss><channel>
          <item><title>Popular game release</title><description>Gaming launch</description></item>
        </channel></rss>"""
        with patch.dict(
            auto_publisher.TREND_FEEDS,
            {"Test RSS": "https://example.test/rss"},
            clear=True,
        ):
            with patch.object(
                auto_publisher.request,
                "urlopen",
                side_effect=lambda *args, **kwargs: io.BytesIO(feed),
            ):
                trends = auto_publisher.fetch_trends()
        self.assertEqual(len(trends), 1)
        self.assertEqual(trends[0]["source"], "Test RSS")
        self.assertEqual(trends[0]["title"], "Popular game release")
        self.assertEqual(trends[0]["description"], "Gaming launch")

    def test_topic_requires_more_than_one_feed_entry(self):
        single = [{"source": "Feed A", "title": "New gaming release", "description": ""}]
        corroborated = single + [
            {"source": "Feed B", "title": "Gaming tournament launch", "description": ""}
        ]
        self.assertIsNone(auto_publisher.select_trending_topic(single, set()))
        selected = auto_publisher.select_trending_topic(corroborated, set())
        self.assertEqual(selected[0], "gaming-release-countdown")

    def test_existing_tools_are_never_reselected(self):
        trends = [
            {"source": "Feed A", "title": "gaming release", "description": ""},
            {"source": "Feed B", "title": "gaming event", "description": ""},
        ]
        selected = auto_publisher.select_trending_topic(
            trends, {"gaming-release-countdown"}
        )
        self.assertIsNone(selected)


if __name__ == "__main__":
    unittest.main()
