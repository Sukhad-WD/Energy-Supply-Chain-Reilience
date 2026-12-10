import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from Agent1.risk_analyzer import analyze_articles
from agents.ranking import rank_suppliers
from utils.scoring import corridor_penalty, live_corridor_risk

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "suppliers.json"

GULF_SUPPLIERS = ("Saudi Aramco", "ADNOC", "KPC", "SOMO")
OUTSIDE_GULF_SUPPLIERS = ("ExxonMobil", "Petrobras", "NNPC")


def load_suppliers():
    with open(DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def news_article(title, source="BBC"):
    return {
        "source": source,
        "title": title,
        "summary": "",
        "url": "",
        "published_at": datetime.now(timezone.utc).isoformat(),
    }


def corridor_risks_from_news(*titles):
    """Run the news analysis (Agent 1) on headlines and keep each corridor's risk."""

    analysis = analyze_articles([news_article(title) for title in titles])

    return {
        name: data["risk_score"]
        for name, data in analysis["corridors"].items()
    }


def scores_by_name(ranked):
    return {supplier["supplier"]: supplier["score"] for supplier in ranked}


class LiveCorridorRiskTests(unittest.TestCase):
    def setUp(self):
        self.suppliers = {
            supplier["supplier"]: supplier for supplier in load_suppliers()
        }

    def test_exposure_follows_the_current_risk_of_the_corridor(self):
        aramco = self.suppliers["Saudi Aramco"]

        self.assertEqual(live_corridor_risk(aramco, {"Strait of Hormuz": 30}), 30)
        self.assertEqual(live_corridor_risk(aramco, {"Strait of Hormuz": 90}), 90)

    def test_gulf_suppliers_are_exposed_and_the_others_are_not(self):
        risks = {"Strait of Hormuz": 80}

        for name in GULF_SUPPLIERS:
            with self.subTest(supplier=name):
                self.assertEqual(live_corridor_risk(self.suppliers[name], risks), 80)

        for name in OUTSIDE_GULF_SUPPLIERS:
            with self.subTest(supplier=name):
                self.assertEqual(live_corridor_risk(self.suppliers[name], risks), 0)

    def test_corridors_the_supplier_does_not_use_are_ignored(self):
        exxon = self.suppliers["ExxonMobil"]

        self.assertEqual(live_corridor_risk(exxon, {"Red Sea": 90}), 0)

    def test_red_sea_affects_russian_supply_but_not_gulf_supply(self):
        risks = {"Red Sea": 80}

        self.assertEqual(live_corridor_risk(self.suppliers["Rosneft"], risks), 80)
        self.assertEqual(live_corridor_risk(self.suppliers["Saudi Aramco"], risks), 0)

    def test_the_riskiest_corridor_on_the_way_counts(self):
        rosneft = self.suppliers["Rosneft"]

        risks = {"Red Sea": 40, "Suez Canal": 70}

        self.assertEqual(live_corridor_risk(rosneft, risks), 70)

    def test_other_spellings_and_letter_case_are_understood(self):
        aramco = self.suppliers["Saudi Aramco"]

        for spelling in (
            "Hormuz Strait",
            "STRAIT OF HORMUZ",
            "  persian gulf  ",
        ):
            with self.subTest(spelling=spelling):
                self.assertEqual(live_corridor_risk(aramco, {spelling: 75}), 75)

    def test_unknown_names_invalid_scores_and_empty_input_are_ignored(self):
        for name, supplier in self.suppliers.items():
            for risks in (
                None,
                {},
                {"Unknown": 90},
                {"": 90},
                {"Strait of Hormuz": "high"},
                {"Strait of Hormuz": True},
            ):
                with self.subTest(supplier=name, risks=risks):
                    self.assertEqual(live_corridor_risk(supplier, risks), 0)


class CorridorPenaltyTests(unittest.TestCase):
    def test_open_corridors_cost_half_of_their_risk(self):
        self.assertEqual(corridor_penalty(0), 0)
        self.assertEqual(corridor_penalty(40), 20)

    def test_closed_corridors_cost_a_fixed_large_amount(self):
        self.assertEqual(corridor_penalty(70), 100)
        self.assertEqual(corridor_penalty(100), 100)


class RankingFollowsTheNewsTests(unittest.TestCase):
    def rank(self, corridor_risks):
        return rank_suppliers(
            load_suppliers(),
            {
                "affected_route": "Unknown",
                "required_volume": 1_500_000,
                "corridor_risks": corridor_risks,
            },
        )

    def test_when_nothing_is_wrong_the_nearest_supplier_comes_first(self):
        ranked = self.rank({})

        self.assertEqual(
            ranked[0]["delivery_days"],
            min(supplier["delivery_days"] for supplier in ranked),
        )

    def test_hormuz_news_moves_gulf_suppliers_down(self):
        risks = corridor_risks_from_news(
            "Tanker attack in Strait of Hormuz halts oil shipments"
        )
        names = [supplier["supplier"] for supplier in self.rank(risks)]

        for gulf in GULF_SUPPLIERS:
            for outside in OUTSIDE_GULF_SUPPLIERS:
                with self.subTest(gulf=gulf, outside=outside):
                    self.assertGreater(names.index(gulf), names.index(outside))

    def test_red_sea_news_only_hurts_suppliers_that_use_the_red_sea(self):
        calm = scores_by_name(self.rank({}))
        risks = corridor_risks_from_news(
            "Red Sea shipping suspended after Houthi attacks"
        )
        during = scores_by_name(self.rank(risks))

        self.assertLess(during["Rosneft"], calm["Rosneft"] - 30)

        for name in GULF_SUPPLIERS + OUTSIDE_GULF_SUPPLIERS:
            with self.subTest(supplier=name):
                self.assertEqual(during[name], calm[name])

    def test_a_riskier_open_corridor_costs_more_points(self):
        low = scores_by_name(self.rank({"Strait of Hormuz": 30}))
        high = scores_by_name(self.rank({"Strait of Hormuz": 60}))

        self.assertLess(high["ADNOC"], low["ADNOC"])
        self.assertEqual(high["ExxonMobil"], low["ExxonMobil"])

    def test_a_closed_corridor_ranks_below_every_open_supplier(self):
        names = [
            supplier["supplier"]
            for supplier in self.rank({"Strait of Hormuz": 70})
        ]

        for gulf in GULF_SUPPLIERS:
            for outside in OUTSIDE_GULF_SUPPLIERS:
                with self.subTest(gulf=gulf, outside=outside):
                    self.assertGreater(names.index(gulf), names.index(outside))

    def test_risk_70_is_the_line_between_open_and_closed(self):
        open_score = scores_by_name(self.rank({"Strait of Hormuz": 69}))
        closed_score = scores_by_name(self.rank({"Strait of Hormuz": 70}))

        self.assertGreater(open_score["ADNOC"] - closed_score["ADNOC"], 50)
        self.assertEqual(open_score["ExxonMobil"], closed_score["ExxonMobil"])

    def test_each_ranked_supplier_reports_its_live_exposure(self):
        ranked = self.rank({"Strait of Hormuz": 80})
        exposure = {
            supplier["supplier"]: supplier["live_corridor_risk"]
            for supplier in ranked
        }

        self.assertEqual(exposure["ADNOC"], 80)
        self.assertEqual(exposure["ExxonMobil"], 0)


class RankingWithOnlyTheAffectedRouteTests(unittest.TestCase):
    """Used when no per-corridor risks are available (for example /api/generate)."""

    def rank(self, **impact):
        impact.setdefault("required_volume", 1_500_000)

        return rank_suppliers(load_suppliers(), impact)

    def test_a_route_without_any_score_is_treated_as_closed(self):
        names = [
            supplier["supplier"]
            for supplier in self.rank(affected_route="Hormuz Strait")
        ]

        for gulf in GULF_SUPPLIERS:
            for outside in OUTSIDE_GULF_SUPPLIERS:
                with self.subTest(gulf=gulf, outside=outside):
                    self.assertGreater(names.index(gulf), names.index(outside))

    def test_the_scenario_risk_score_decides_how_harsh_the_penalty_is(self):
        tense = self.rank(affected_route="Strait of Hormuz", risk_score=55)
        severe = self.rank(affected_route="Strait of Hormuz", risk_score=80)

        self.assertIn(tense[0]["supplier"], GULF_SUPPLIERS)
        self.assertIn(severe[0]["supplier"], OUTSIDE_GULF_SUPPLIERS)

    def test_an_unknown_route_changes_nothing(self):
        ranked = self.rank(affected_route="Unknown", risk_score=10)

        self.assertIn(ranked[0]["supplier"], GULF_SUPPLIERS)


class SupplierDataTests(unittest.TestCase):
    def test_every_supplier_has_a_distance_and_matching_delivery_days(self):
        # distance_nm is the source of truth; delivery_days is distance at 13 knots.
        for supplier in load_suppliers():
            with self.subTest(supplier=supplier["supplier"]):
                self.assertGreater(supplier["distance_nm"], 0)
                days = supplier["distance_nm"] / (13 * 24)
                self.assertLessEqual(abs(supplier["delivery_days"] - days), 1)

    def test_every_supplier_lists_the_corridors_it_passes_through(self):
        for supplier in load_suppliers():
            with self.subTest(supplier=supplier["supplier"]):
                self.assertTrue(supplier["passes_through"])


if __name__ == "__main__":
    unittest.main()
