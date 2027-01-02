"""Synthetic roster references; no media, network, or identity inference."""

import copy
import unittest

try:
    from .jersey_reference import canonical_number, lookup_reference, roster_index
except ImportError:
    from jersey_reference import canonical_number, lookup_reference, roster_index


class JerseyReferenceTest(unittest.TestCase):
    def setUp(self):
        self.teams = {
            "Home": [{"name": "Player, One", "jersey": "05"},
                     {"name": "Player, Zero", "jersey": "00"}],
            "Away": [{"name": "Player, Two", "jersey": "5"}],
        }
        self.index = roster_index(self.teams)

    def test_display_padding_normalizes_without_collapsing_double_zero(self):
        for source, expected in [("05", "5"), ("01", "1"), ("10", "10"),
                                 ("0", "0"), ("00", "00")]:
            with self.subTest(source=source):
                self.assertEqual(canonical_number(source), expected)

    def test_invalid_number_values_are_rejected(self):
        for value in [None, 5, True, "", "005", " 5", "5 ", "+5", "５", "A5"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                canonical_number(value)

    def test_number_is_scoped_to_named_team(self):
        self.assertEqual(lookup_reference(self.index, "Home", "5")["name"], "Player, One")
        self.assertEqual(lookup_reference(self.index, "Away", "05")["name"], "Player, Two")

    def test_no_team_never_guesses_from_an_otherwise_unique_number(self):
        self.assertIsNone(lookup_reference(self.index, None, "00"))

    def test_single_zero_is_not_repaired_to_double_zero(self):
        self.assertIsNone(lookup_reference(self.index, "Home", "0"))
        self.assertEqual(lookup_reference(self.index, "Home", "00")["jersey"], "00")

    def test_distinct_zero_players_can_coexist(self):
        self.teams["Home"].append({"name": "Player, Single", "jersey": "0"})
        index = roster_index(self.teams)
        self.assertNotEqual(lookup_reference(index, "Home", "0"),
                            lookup_reference(index, "Home", "00"))

    def test_unknown_team_or_number_abstains(self):
        for team, number in [("Other", "5"), ("Home", "99"), ("Home", None)]:
            with self.subTest(team=team, number=number):
                self.assertIsNone(lookup_reference(self.index, team, number))

    def test_normalized_duplicate_numbers_rejected(self):
        self.teams["Home"].append({"name": "Player, Duplicate", "jersey": "5"})
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            roster_index(self.teams)

    def test_duplicate_names_rejected(self):
        self.teams["Home"].append({"name": "PLAYER,ONE", "jersey": "12"})
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            roster_index(self.teams)

    def test_invalid_roster_shapes_rejected(self):
        for teams in [None, [], {}, {"": []}, {" Home": []}, {"Home": []},
                      {"Home": {}}, {"Home": [None]},
                      {"Home": [{"name": "", "jersey": "1"}]},
                      {"Home": [{"name": "Player"}]}]:
            with self.subTest(teams=teams), self.assertRaises(ValueError):
                roster_index(teams)

    def test_input_and_index_are_not_mutated(self):
        original = copy.deepcopy(self.teams)
        result = lookup_reference(self.index, "Home", "5")
        result["name"] = "Changed"
        self.assertEqual(self.teams, original)
        self.assertEqual(self.index["Home"]["5"]["name"], "Player, One")


if __name__ == "__main__":
    unittest.main()
