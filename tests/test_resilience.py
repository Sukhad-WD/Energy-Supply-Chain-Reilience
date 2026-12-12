import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import Agent1.main as agent1_main
import app as app_module
import services.llm_service as llm_service

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "suppliers.json"

IMPACT = {
    "risk_score": 78,
    "reserve_days": 20,
    "price_increase": 12,
    "required_volume": 1_000_000,
    "affected_route": "Strait of Hormuz",
    "affected_refineries": ["Jamnagar"],
}


def sample_suppliers():
    with open(DATA_FILE, "r", encoding="utf-8") as file:
        suppliers = json.load(file)[:3]

    for supplier in suppliers:
        supplier["score"] = 50

    return suppliers


def hormuz_article():
    return {
        "source": "BBC",
        "title": "Tanker attack in Strait of Hormuz halts oil shipments",
        "summary": "",
        "url": "",
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


class MissingGeminiKeyTests(unittest.TestCase):
    def setUp(self):
        llm_service._chain = None
        self.addCleanup(setattr, llm_service, "_chain", None)

    def test_the_report_gives_a_clear_error_when_the_key_is_missing(self):
        with patch("services.llm_service.os.getenv", return_value=None):
            with self.assertRaises(llm_service.ReportUnavailable) as caught:
                llm_service.generate_procurement_report(
                    IMPACT,
                    sample_suppliers(),
                )

        self.assertIn("GEMINI_API_KEY", str(caught.exception))


class DescribeAiErrorTests(unittest.TestCase):
    def test_a_missing_key_is_explained(self):
        error = llm_service.ReportUnavailable("GEMINI_API_KEY is not set")

        self.assertIn("GEMINI_API_KEY", llm_service.describe_ai_error(error))

    def test_a_used_up_quota_is_explained(self):
        error = Exception("429 RESOURCE_EXHAUSTED: quota exceeded")

        self.assertIn("quota", llm_service.describe_ai_error(error))

    def test_other_errors_do_not_leak_internal_details(self):
        error = Exception("secret internal detail at /srv/app/key.txt")

        message = llm_service.describe_ai_error(error)

        self.assertNotIn("secret", message)
        self.assertNotIn("/srv", message)


class BuildAiReportTests(unittest.TestCase):
    def test_a_working_report_comes_with_its_pdf_and_no_warnings(self):
        with patch.object(
            app_module, "generate_procurement_report", return_value="REPORT"
        ), patch.object(app_module, "create_pdf", return_value="report.pdf"):
            result = app_module.build_ai_report(IMPACT, sample_suppliers())

        self.assertEqual(result, ("REPORT", "report.pdf", []))

    def test_a_failing_report_gives_a_warning_instead_of_an_error(self):
        failure = llm_service.ReportUnavailable("GEMINI_API_KEY is not set")

        with patch.object(
            app_module, "generate_procurement_report", side_effect=failure
        ), patch.object(app_module, "create_pdf") as create_pdf:
            with self.assertLogs(app_module.logger, level="ERROR"):
                report, pdf, warnings = app_module.build_ai_report(
                    IMPACT,
                    sample_suppliers(),
                )

        self.assertIsNone(report)
        self.assertIsNone(pdf)
        self.assertEqual(len(warnings), 1)
        self.assertIn("AI report unavailable", warnings[0])
        create_pdf.assert_not_called()


class Agent1FallbackTests(unittest.TestCase):
    def run_agent1(self, articles, ai_result):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            agent1_main, "BASE_DIR", Path(folder)
        ), patch.object(
            agent1_main, "fetch_news", return_value=articles
        ), patch.object(
            agent1_main, "analyze_events_with_ai", **ai_result
        ):
            return agent1_main.run_agent1()

    def test_when_the_ai_fails_the_rule_based_analysis_is_used(self):
        with self.assertLogs(agent1_main.logger, level="ERROR"):
            analysis = self.run_agent1(
                [hormuz_article()],
                {"side_effect": RuntimeError("Gemini is down")},
            )

        self.assertIn("Strait of Hormuz", analysis["corridors"])
        self.assertEqual(len(analysis["warnings"]), 1)
        self.assertIn("AI event analysis", analysis["warnings"][0])

    def test_when_the_ai_works_there_are_no_warnings(self):
        analysis = self.run_agent1(
            [hormuz_article()],
            {"return_value": []},
        )

        self.assertEqual(analysis["warnings"], [])

    def test_no_articles_gives_a_warning(self):
        analysis = self.run_agent1([], {"return_value": []})

        self.assertTrue(
            any("No news articles" in warning for warning in analysis["warnings"])
        )


if __name__ == "__main__":
    unittest.main()
