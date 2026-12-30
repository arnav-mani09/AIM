"""Synthetic, offline parser tests; never read private game artifacts."""

import hashlib
import unittest

from sidearm_reference import parse_reference


def event(clock, description, team="Calvin", score=None, mobile=None):
    away, home = ("", "") if score is None else map(str, score)
    values = [clock, description if team == "Trine" else "", away, "", home,
              description if team == "Calvin" else "", "", "", mobile or description]
    return "<tr>" + "".join(f"<td>{value}</td>" for value in values) + "</tr>"


def play(period, rows):
    values = ["Time Remaining", "Trine", "Away Team Score", "Play Team Indicator",
              "Home Team Score", "Calvin", "Game Score", "Team Indicator", "Play"]
    return (f'<table class="sidearm-table play-by-play"><caption>Play By Play - {period}</caption>'
            + "<thead><tr>" + "".join(f"<th>{value}</th>" for value in values)
            + "</tr></thead><tbody>" + rows + "</tbody></table>")


def box(team, jersey, name, total, fg, three, ft="0-0"):
    stats = {"FG": fg, "3PT": three, "FT": ft, "PTS": str(total)}
    columns = "".join(f'<td data-label="{label}">{value}</td>' for label, value in stats.items())
    return (f'<table class="overall-stats"><caption>{team} {total}</caption>'
            + f'<tbody><tr><td>{jersey}</td><td><span class="mobile-jersey-number">{jersey}</span>'
            + f'<a href="/roster/player">{name}</a></td>{columns}</tr></tbody>'
            + f'<tfoot><tr><td></td><td>Totals</td>{columns}</tr></tfoot></table>')


def page(first=None, second=None, home_box=None):
    summary = ('<table><caption>Team Score By Half</caption><tr><th>Team</th></tr>'
               '<tr><td><span>Trine</span><span>Trine</span></td><td>0</td><td>2</td><td>2</td><td>1-1</td></tr>'
               '<tr><td><span class="winner"><span>Winner</span></span><span>Calvin</span><span>Calvin</span></td>'
               '<td>3</td><td>2</td><td>5</td><td>1-1</td></tr></table>')
    if first is None:
        first = (event("18:00", "GOOD 3PTR by EXAMPLE,ONE", score=(0, 3))
                 + event("--", "ASSIST by EXAMPLE,ONE")
                 + event("17:00", "REBOUND DEF by TEAM", "Trine"))
    if second is None:
        second = (event("19:00", "GOOD LAYUP by EXAMPLE,ONE(in the paint)", score=(0, 5))
                  + event("18:00", "GOOD JUMPER by EXAMPLE,TWO", "Trine", (2, 5)))
    return ("<html>" + summary + (home_box or box("Calvin", "00", "Example, One", 5, "2-3", "1-1"))
            + box("Trine", "05", "Example,Two", 2, "1-2", "0-0")
            + play("1st Half", first) + play("2nd Half", second) + "</html>").encode()


class SidearmReferenceTest(unittest.TestCase):
    def test_reconciliation_provenance_and_string_jersey(self):
        raw = page()
        result = parse_reference(raw, "https://example.edu/boxscore", {"Calvin": [3, 2], "Trine": [0, 2]})
        self.assertEqual(len(result["events"]), 5)
        self.assertEqual(result["source"]["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["source"]["bytes"], len(raw))
        self.assertEqual(result["reconciliation"]["final_scores"], {"Calvin": 5, "Trine": 2})
        self.assertEqual(result["events"][0]["player"], {"name": "Example, One", "jersey": "00"})
        self.assertEqual(result["teams"]["Trine"]["players"][0]["jersey"], "05")
        self.assertEqual(result["events"][0]["source_row"]["row_index"], 2)
        self.assertEqual(len({event["reference_id"] for event in result["events"]}), 5)
        self.assertFalse(result["recording_aligned"])
        self.assertFalse(result["untouched_holdout"])

    def test_inherited_clock_explicitly_preserves_source(self):
        events = parse_reference(page())["events"]
        self.assertEqual(events[1]["raw_clock"], "--")
        self.assertEqual(events[1]["clock"], "18:00")
        self.assertTrue(events[1]["clock_inherited"])
        self.assertEqual(events[1]["clock_source_reference_id"], events[0]["reference_id"])
        self.assertFalse(events[3]["clock_inherited"])

    def test_team_action_not_invented_player(self):
        team_event = parse_reference(page())["events"][2]
        self.assertEqual(team_event["team"], "Trine")
        self.assertEqual(team_event["player_name_raw"], "TEAM")
        self.assertIsNone(team_event["player"])

    def test_mobile_content_is_not_an_extra_event(self):
        first = event("18:00", "GOOD 3PTR by EXAMPLE,ONE", score=(0, 3), mobile="untrusted mobile duplicate")
        result = parse_reference(page(first=first))
        self.assertEqual(len(result["events"]), 3)
        self.assertEqual(result["events"][0]["points"], 3)

    def test_identical_same_clock_free_throws_remain_distinct(self):
        first = (event("18:00", "GOOD FT by EXAMPLE,ONE", score=(0, 1))
                 + event("--", "GOOD FT by EXAMPLE,ONE", score=(0, 2))
                 + event("18:00", "GOOD FT by EXAMPLE,ONE", score=(0, 3)))
        home_box = box("Calvin", "00", "Example, One", 5, "1-3", "0-0", "3-3")
        result = parse_reference(page(first=first, home_box=home_box))
        self.assertEqual([entry["points"] for entry in result["events"][:3]], [1, 1, 1])

    def test_cannot_inherit_first_clock_or_cross_period(self):
        for first, second in [(event("--", "GOOD 3PTR by EXAMPLE,ONE", score=(0, 3)), None),
                              (None, event("--", "GOOD LAYUP by EXAMPLE,ONE", score=(0, 5)))]:
            with self.subTest(first=first, second=second), self.assertRaisesRegex(ValueError, "inherit"):
                parse_reference(page(first=first, second=second))

    def test_invalid_clock_or_clock_increase(self):
        for clock in ("18:99", "garbage", "19:00"):
            first = event("18:00", "GOOD 3PTR by EXAMPLE,ONE", score=(0, 3)) + event(clock, "ASSIST by EXAMPLE,ONE")
            with self.subTest(clock=clock), self.assertRaises(ValueError):
                parse_reference(page(first=first))

    def test_bad_score_progression_fails(self):
        with self.assertRaisesRegex(ValueError, "progression"):
            parse_reference(page(first=event("18:00", "GOOD 3PTR by EXAMPLE,ONE", score=(0, 4))))

    def test_bad_box_and_period_summary_fail(self):
        for raw in (page().replace(b'FG">2-3', b'FG">1-3'),
                    page().replace(b"<td>3</td><td>2</td><td>5</td>", b"<td>4</td><td>2</td><td>5</td>")):
            with self.assertRaises(ValueError):
                parse_reference(raw)

    def test_requested_game_must_match(self):
        with self.assertRaisesRegex(ValueError, "requested game"):
            parse_reference(page(), expected_period_scores={"Calvin": [38, 32], "Trine": [17, 36]})

    def test_ambiguous_desktop_row_fails(self):
        raw = page().replace(b"<td>18:00</td><td></td>", b"<td>18:00</td><td>FOUL by EXAMPLE,TWO</td>", 1)
        with self.assertRaisesRegex(ValueError, "ambiguous desktop"):
            parse_reference(raw)

    def test_missing_rows_or_mobile_only_layout_fail(self):
        for raw in (page(first=""), page().replace(b"<td></td><td></td><td>GOOD 3PTR", b"<td></td><td>GOOD 3PTR", 1)):
            with self.assertRaises(ValueError):
                parse_reference(raw)

    def test_unrecognized_scoring_action_or_player_fails(self):
        for description in ("GOOD HOOK by EXAMPLE,ONE", "GOOD 3PTR by EXAMPLE,TYPO"):
            with self.subTest(description=description), self.assertRaisesRegex(ValueError, "Unrecognized"):
                parse_reference(page(first=event("18:00", description, score=(0, 3))))

    def test_player_box_cannot_be_matched_to_wrong_scorer(self):
        raw = page()
        extra = box("Calvin", "01", "Other,Player", 0, "0-0", "0-0")
        extra_row = extra.split("<tbody>")[1].split("</tbody>")[0]
        raw = raw.replace(b"</tbody><tfoot>", extra_row.encode() + b"</tbody><tfoot>", 1)
        raw = raw.replace(b"by EXAMPLE,ONE", b"by OTHER,PLAYER")
        with self.assertRaisesRegex(ValueError, "player box"):
            parse_reference(raw)

    def test_duplicate_box_and_unclosed_table_fail(self):
        for raw in (page() + box("Calvin", "00", "Example,One", 5, "2-3", "1-1").encode(),
                    page() + b"<table><tr><td>unfinished"):
            with self.assertRaises(ValueError):
                parse_reference(raw)

    def test_period_order_and_unknown_labels_fail(self):
        for label in (b"2nd Half", b"Overtime", b"Unknown"):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "period"):
                parse_reference(page().replace(b"1st Half", label))


if __name__ == "__main__":
    unittest.main()
