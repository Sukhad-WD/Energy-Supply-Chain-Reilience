import os
import unittest
from unittest.mock import MagicMock, patch

import requests

import Agent1.ai_event_analyzer as ai_event_analyzer
import Agent1.news_fetchers as news_fetchers
import services.llm_service as llm_service

RSS_WITH_ONE_ENERGY_ARTICLE = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Test</title>
<item>
  <title>Tanker attack in Strait of Hormuz halts oil shipments</title>
  <description>Shipping has stopped.</description>
  <link>https://example.com/a</link>
</item>
</channel></rss>"""


class NewsDownloadTests(unittest.TestCase):
    def test_every_download_has_a_time_limit(self):
        response = MagicMock(content=RSS_WITH_ONE_ENERGY_ARTICLE)

        with patch.object(
            news_fetchers.requests, "get", return_value=response
        ) as get:
            news_fetchers.fetch_news()

        self.assertEqual(get.call_count, len(news_fetchers.RSS_FEEDS))

        for call in get.call_args_list:
            self.assertEqual(
                call.kwargs["timeout"],
                news_fetchers.FEED_TIMEOUT_SECONDS,
            )

    def test_a_site_that_times_out_does_not_stop_the_other_one(self):
        working = MagicMock(content=RSS_WITH_ONE_ENERGY_ARTICLE)

        with patch.object(
            news_fetchers.requests,
            "get",
            side_effect=[requests.Timeout("too slow"), working],
        ):
            articles = news_fetchers.fetch_news()

        self.assertEqual(len(articles), 1)
        self.assertIn("Hormuz", articles[0]["title"])

    def test_a_site_that_answers_with_an_error_is_skipped(self):
        broken = MagicMock()
        broken.raise_for_status.side_effect = requests.HTTPError("500")

        with patch.object(news_fetchers.requests, "get", return_value=broken):
            articles = news_fetchers.fetch_news()

        self.assertEqual(articles, [])


class GeminiTimeLimitTests(unittest.TestCase):
    def setUp(self):
        llm_service._chain = None
        self.addCleanup(setattr, llm_service, "_chain", None)

    def test_the_report_client_has_a_time_limit_and_does_not_retry_silently(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch.object(
            llm_service, "ChatGoogleGenerativeAI"
        ) as client, patch.object(llm_service, "prompt", MagicMock()):
            llm_service._get_chain()

        self.assertEqual(client.call_args.kwargs["timeout"], 45)
        self.assertEqual(client.call_args.kwargs["max_retries"], 1)

    def test_the_news_analysis_client_has_a_time_limit_too(self):
        article = {"title": "Tanker attack", "summary": "", "source": "BBC"}

        with patch.object(
            ai_event_analyzer, "ChatGoogleGenerativeAI"
        ) as client:
            client.return_value.invoke.side_effect = RuntimeError("stop here")

            with self.assertRaises(RuntimeError):
                ai_event_analyzer.analyze_events_with_ai([article])

        self.assertEqual(client.call_args.kwargs["timeout"], 45)
        self.assertEqual(client.call_args.kwargs["max_retries"], 1)

    def test_a_temporary_gemini_error_is_tried_twice_and_then_given_up(self):
        chain = MagicMock()
        chain.invoke.side_effect = Exception("503 UNAVAILABLE")
        llm_service._chain = chain

        impact = {
            "risk_score": 78,
            "reserve_days": 20,
            "price_increase": 12,
            "required_volume": 1_000_000,
            "affected_route": "Strait of Hormuz",
            "affected_refineries": ["Jamnagar"],
        }
        supplier = {
            "supplier": "A", "country": "X", "cost_per_barrel": 70,
            "delivery_days": 5, "available_volume": 1, "risk": 10, "score": 50,
        }

        with patch.object(llm_service.time, "sleep"):
            with self.assertRaises(Exception):
                llm_service.generate_procurement_report(impact, [supplier])

        self.assertEqual(chain.invoke.call_count, 2)


if __name__ == "__main__":
    unittest.main()
