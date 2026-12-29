import hashlib
import unittest

from scoring_reference import extract_reference


def row(clock, home_score, away_score, description, home=True, mobile=None):
    cells = [clock, "" if home else description, str(away_score), "", str(home_score), description if home else "", "", "", mobile or description]
    return "<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>"


def page(*periods):
    return ("<html>" + "".join('<table class="sidearm-table play-by-play"><tbody>' + period + "</tbody></table>" for period in periods) + "</html>").encode()


class ScoringReferenceTest(unittest.TestCase):
    def test_identical_same_clock_free_throws_remain_two_events(self):
        raw = page(row("18:02", 1, 0, "GOOD FT by PLAYER,ONE") + row("18:02", 2, 0, "GOOD FT by PLAYER,ONE"))
        result = extract_reference(raw, "Home", "Away", 2, 0)
        events = result["scoring_events"]
        self.assertEqual(len(events), 2)
        self.assertNotEqual(events[0]["reference_id"], events[1]["reference_id"])
        self.assertTrue(all(event["recording_second"] is None for event in events))
        self.assertEqual(result["source_html_sha256"], hashlib.sha256(raw).hexdigest())

    def test_mobile_descriptions_are_never_counted(self):
        raw = page(row("19:00", 2, 0, "GOOD LAYUP by PLAYER,ONE", mobile="GOOD 3PTR by OTHER,PLAYER"))
        self.assertEqual(len(extract_reference(raw, "Home", "Away", 2, 0)["scoring_events"]), 1)

    def test_periods_and_away_scores(self):
        raw = page(row("01:00", 0, 3, "GOOD 3PTR by PLAYER,ONE", home=False), row("19:00", 2, 3, "GOOD DUNK by PLAYER,TWO"))
        events = extract_reference(raw, "Home", "Away", 2, 3)["scoring_events"]
        self.assertEqual([event["period"] for event in events], [1, 2])
        self.assertEqual([event["team"] for event in events], ["Away", "Home"])

    def test_missing_rows_and_score_disagreement_rejected(self):
        for raw in (page(), page(row("19:00", 4, 0, "GOOD LAYUP by PLAYER,ONE")), page(row("19:00", 2, 1, "GOOD LAYUP by PLAYER,ONE"))):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                extract_reference(raw, "Home", "Away", 2, 0)

    def test_invalid_clocks_unsupported_types_and_layout_fail(self):
        cases = [page(row("--", 2, 0, "GOOD LAYUP by PLAYER,ONE")), page(row("19:99", 2, 0, "GOOD LAYUP by PLAYER,ONE")), page(row("19:00", 2, 0, "GOOD UNKNOWN by PLAYER,ONE")), page("<tr><td>19:00</td></tr>")]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                extract_reference(raw, "Home", "Away", 2, 0)

    def test_expected_totals_and_team_names_are_validated(self):
        raw = page(row("19:00", 2, 0, "GOOD LAYUP by PLAYER,ONE"))
        for home, away, total in (("Home", "Home", 2), ("", "Away", 2), ("Home", "Away", 3), ("Home", "Away", True)):
            with self.subTest(home=home, away=away, total=total), self.assertRaises(ValueError):
                extract_reference(raw, home, away, total, 0)


if __name__ == "__main__":
    unittest.main()
