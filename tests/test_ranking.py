import json
import unittest
from pathlib import Path

from agents.ranking import rank_suppliers
from utils.scoring import route_penalty

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "suppliers.json"

GULF_SUPPLIERS = ("Saudi Aramco", "ADNOC", "KPC", "SOMO")
OUTSIDE_GULF_SUPPLIERS = ("ExxonMobil", "Petrobras", "NNPC")


def load_suppliers():
    with open(DATA_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


class RoutePenaltyTests(unittest.TestCase):
    def setUp(self):
        self.suppliers = {
            supplier["supplier"]: supplier for supplier in load_suppliers()
        }

    def test_gulf_suppliers_are_penalised_when_hormuz_is_disrupted(self):
        for name in GULF_SUPPLIERS:
            with self.subTest(supplier=name):
                self.assertEqual(
                    route_penalty(self.suppliers[name], "Strait of Hormuz"),
                    40,
                )

    def test_suppliers_outside_the_corridor_are_not_penalised(self):
        for name in OUTSIDE_GULF_SUPPLIERS:
            with self.subTest(supplier=name):
                self.assertEqual(
                    route_penalty(self.suppliers[name], "Strait of Hormuz"),
                    0,
                )

    def test_other_spellings_and_letter_case_are_understood(self):
        aramco = self.suppliers["Saudi Aramco"]

        for spelling in (
            "Hormuz Strait",
            "STRAIT OF HORMUZ",
            "  persian gulf  ",
        ):
            with self.subTest(spelling=spelling):
                self.assertEqual(route_penalty(aramco, spelling), 40)

    def test_unknown_or_empty_route_penalises_nobody(self):
        for name, supplier in self.suppliers.items():
            for route in ("", "Unknown", None):
                with self.subTest(supplier=name, route=route):
                    self.assertEqual(route_penalty(supplier, route), 0)

    def test_red_sea_hits_russian_supply_but_not_gulf_supply(self):
        self.assertEqual(route_penalty(self.suppliers["Rosneft"], "Red Sea"), 40)
        self.assertEqual(route_penalty(self.suppliers["Saudi Aramco"], "Red Sea"), 0)


class RankingTests(unittest.TestCase):
    def rank(self, affected_route):
        return rank_suppliers(
            load_suppliers(),
            {"affected_route": affected_route, "required_volume": 1_500_000},
        )

    def test_hormuz_disruption_moves_gulf_suppliers_down(self):
        names = [supplier["supplier"] for supplier in self.rank("Strait of Hormuz")]

        for gulf in GULF_SUPPLIERS:
            for outside in OUTSIDE_GULF_SUPPLIERS:
                with self.subTest(gulf=gulf, outside=outside):
                    self.assertGreater(names.index(gulf), names.index(outside))

    def test_without_a_disruption_gulf_suppliers_keep_their_advantage(self):
        top = self.rank("Unknown")[0]["supplier"]

        self.assertIn(top, GULF_SUPPLIERS)


if __name__ == "__main__":
    unittest.main()
