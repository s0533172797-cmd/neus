"""Read-only, mocked regressions for scheduler and official RSS transport."""
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import requests
import news_bot
import publishers
import scheduled_news


class NewsReliabilityTest(unittest.TestCase):
    def test_audio_revision_does_not_reinitialize_existing_sources(self):
        state = news_bot.load_state(Path("/nonexistent/news-regression-state.json"))
        state.update(initialized=["old", "gone"], bootstrap_revision="previous")
        settings = {"sources": [{"id": "old"}, {"id": "new"}]}
        seen = {}
        def scan(source, opts, urls, initialized, now):
            seen[source["id"]] = initialized
            return source["id"], [], [], "", {}, "rss test"
        with patch.object(scheduled_news, "revision", return_value="audio-only-update"),              patch.object(scheduled_news, "save_state"),              patch.object(news_bot, "scan_source", side_effect=scan):
            self.assertEqual(scheduled_news.scan_once(settings, state), 2)
        self.assertEqual(seen, {"old": True, "new": False})
        self.assertEqual(state["initialized"], ["old"])

    def test_inline_html_does_not_create_artificial_paragraphs(self):
        body=publishers._body_text("<div>שלום <strong>עולם</strong> איך <span>אתם</span> היום.</div>"
                                   "<div>משפט נוסף.</div>", "", "", identified_body=True)
        self.assertEqual(body,"שלום עולם איך אתם היום.\nמשפט נוסף.")

    def test_single_feed_timeout_retry_once_succeeds(self):
        source={"id":"hmnews","listings":[{"kind":"rss","url":"https://example.test/feed"}]}
        response=SimpleNamespace(url=source["listings"][0]["url"])
        item=publishers.Story(source["id"],"https://example.test/article","Test")
        with patch.object(publishers,"fetch",side_effect=[requests.ReadTimeout(),response]) as fetch,              patch.object(publishers,"rss_stories",return_value=[item]):
            found,error,listing=publishers.read_listing(source)
        self.assertEqual(found,[item])
        self.assertEqual(error,"")
        self.assertEqual(fetch.call_count,2)

    def test_single_feed_timeout_retry_bounded(self):
        source={"id":"hmnews","listings":[{"kind":"rss","url":"https://example.test/feed"}]}
        with patch.object(publishers,"fetch",side_effect=requests.ReadTimeout()) as fetch:
            found,error,listing=publishers.read_listing(source)
        self.assertEqual(found,[])
        self.assertEqual(fetch.call_count,2)
        self.assertIn("ReadTimeout",error)

    def test_single_feed_http_access_denial_not_retried(self):
        source={"id":"hmnews","listings":[{"kind":"rss","url":"https://example.test/feed"}]}
        for status in [403,429]:
            response=requests.Response()
            response.status_code=status
            with patch.object(publishers,"fetch",side_effect=requests.HTTPError(response=response)) as fetch:
                found,error,listing=publishers.read_listing(source)
            self.assertEqual(found,[])
            self.assertEqual(fetch.call_count,1)
            self.assertIn(str(status),error)

    def test_multi_feed_uses_existing_next_source_not_repeat(self):
        source={"id":"walla","listings":[{"kind":"rss","url":"https://example.test/feed"},
                                        {"kind":"html","url":"https://example.test/"}]}
        response=SimpleNamespace(url=source["listings"][1]["url"])
        item=publishers.Story(source["id"],"https://example.test/article","Test")
        with patch.object(publishers,"fetch",side_effect=[requests.ReadTimeout(),response]) as fetch,              patch.object(publishers,"html_stories",return_value=[item]):
            found,error,listing=publishers.read_listing(source)
        self.assertEqual(found,[item])
        self.assertEqual(error,"")
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(fetch.call_args_list[-1].args[1],"https://example.test/")


if __name__ == "__main__":
    unittest.main()
