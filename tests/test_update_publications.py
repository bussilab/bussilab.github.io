import subprocess
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import update_publications as publications


class IrisDownloadsTest(unittest.TestCase):
    def test_query_values_are_encoded_and_unicode_html_is_preserved(self):
        html = "<html>Český author</html>"
        result = subprocess.CompletedProcess([], 0, stdout=html, stderr="")
        with patch.object(publications.subprocess, "run", return_value=result) as run:
            self.assertEqual(
                publications.fetch_iris_html(
                    "https://iris.sissa.it/simple-search",
                    {"filter_value": "Český & Bussi", "start": 100},
                ),
                html,
            )
        url = run.call_args.args[0][-1]
        self.assertEqual(
            parse_qs(urlsplit(url).query),
            {"filter_value": ["Český & Bussi"], "start": ["100"]},
        )

    def test_http_failure_includes_url_and_status(self):
        error = subprocess.CalledProcessError(
            22, ["curl"], stderr="curl: (22) The requested URL returned error: 403"
        )
        with patch.object(publications.subprocess, "run", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, r"IRIS URL https://iris.sissa.it/.*403"):
                publications.fetch_iris_html("https://iris.sissa.it/handle/example")

    def test_missing_curl_and_timeout_have_clear_errors(self):
        for error, message in (
            (FileNotFoundError(), "require curl"),
            (subprocess.TimeoutExpired(["curl"], 100), "Timed out fetching IRIS URL"),
        ):
            with self.subTest(error=type(error).__name__):
                with patch.object(publications.subprocess, "run", side_effect=error):
                    with self.assertRaisesRegex(RuntimeError, message):
                        publications.fetch_iris_html("https://iris.sissa.it/")

    def test_search_does_not_return_partial_results_after_download_failure(self):
        with patch.object(
            publications, "fetch_iris_html",
            side_effect=[
                '<a href="/handle/20.500.11767/145810">Publication</a>',
                RuntimeError("IRIS request failed: 504"),
            ],
        ):
            with self.assertRaisesRegex(RuntimeError, "504"):
                publications.iris_fetch_handles("Bussi")

    def test_downloaded_html_is_parsed_into_publication_metadata(self):
        html = """<table>
            <tr><td>dc.authority.people</td><td>Bussi, Giovanni</td><td></td></tr>
            <tr><td>dc.title</td><td>A publication</td><td></td></tr>
            <tr><td>dc.date.issued</td><td>2026</td><td></td></tr>
        </table>"""
        with patch.object(publications, "fetch_iris_html", return_value=html):
            record = publications.iris_get("20.500.11767/145810", raw=True)
        self.assertEqual(record["authors"], ["Bussi"])
        self.assertEqual(record["title"], "A publication")
        self.assertEqual(record["year"], "2026")
        self.assertEqual(record["handle"], "20.500.11767/145810")
        self.assertIn(("dc.title", "A publication"), record["iris_raw"])


if __name__ == "__main__":
    unittest.main()
