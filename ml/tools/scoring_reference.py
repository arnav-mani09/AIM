"""Extract auditable scoring references from a saved Sidearm play-by-play page.

These are official event references, not recording timestamps or detector labels.
No network access, prediction review, or footage inspection is performed here.
"""

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path


class PlayRows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.half = 0
        self.cell = None
        self.row = []
        self.rows = []
        self.row_number = 0

    @property
    def active(self):
        return bool(self.tables and self.tables[-1])

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.active:
                raise ValueError("Nested play-by-play tables are unsupported")
            active = "play-by-play" in dict(attrs).get("class", "").split()
            self.tables.append(active)
            if active:
                self.half += 1
                self.row_number = 0
        elif self.active and tag == "tr":
            self.row = []
        elif self.active and tag == "td":
            self.cell = []

    def handle_data(self, data):
        if self.active and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if self.active and tag == "td" and self.cell is not None:
            self.row.append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        elif self.active and tag == "tr" and self.row:
            self.row_number += 1
            self.rows.append((self.half, self.row_number, self.row))
        elif tag == "table" and self.tables:
            self.tables.pop()


def point_value(description):
    if description.startswith("GOOD FT "):
        return 1
    if description.startswith("GOOD 3PTR "):
        return 3
    if description.startswith(("GOOD LAYUP ", "GOOD JUMPER ", "GOOD DUNK ", "GOOD TIPIN ")):
        return 2
    raise ValueError(f"Unsupported scoring description: {description}")


def read_score(value):
    match = re.fullmatch(r"(\d+)(?:\s+\([+-]\d+\))?", value)
    if not match:
        raise ValueError(f"Invalid official scoreboard cell: {value}")
    return int(match.group(1))


def extract_reference(raw, home, away, expected_home, expected_away, source_url=None):
    if not isinstance(home, str) or not isinstance(away, str) or not home.strip() or not away.strip() or home.strip() == away.strip():
        raise ValueError("Home and away must be distinct nonempty team names")
    if any(type(value) is not int or value < 0 for value in (expected_home, expected_away)):
        raise ValueError("Expected final scores must be nonnegative integers")
    home, away = home.strip(), away.strip()
    parser = PlayRows()
    parser.feed(raw.decode("utf-8-sig"))
    if parser.tables:
        raise ValueError("Unclosed source table")
    events = []
    score = {home: 0, away: 0}
    for period, row_number, row in parser.rows:
        if len(row) != 9:
            raise ValueError("Unsupported play-by-play row layout; expected nine cells")
        descriptions = [(away, row[1]), (home, row[5])]
        makes = [(team, description) for team, description in descriptions if description.startswith("GOOD ")]
        if not makes:
            continue
        if len(makes) != 1:
            raise ValueError("Ambiguous scoring row")
        if not re.fullmatch(r"\d{2}:[0-5]\d", row[0]):
            raise ValueError("Scoring rows require an explicit valid game clock")
        team, description = makes[0]
        points = point_value(description)
        after = {home: read_score(row[4]), away: read_score(row[2])}
        expected = {**score, team: score[team] + points}
        if after != expected:
            raise ValueError(f"Official score progression disagrees at period {period}, {row[0]}")
        events.append({
            "reference_id": f"period-{period}-row-{row_number}",
            "period": period,
            "game_clock": row[0],
            "team": team,
            "points": points,
            "description": description,
            "score_after": after,
            "recording_visibility": "not_reviewed",
            "recording_second": None,
        })
        score = after
    if not events or score != {home: expected_home, away: expected_away}:
        raise ValueError("Extracted scoring references do not match expected final scores")
    return {
        "schema_version": 1,
        "source_url": source_url,
        "source_html_sha256": hashlib.sha256(raw).hexdigest(),
        "role": "training_development",
        "point_totals": score,
        "scoring_events": events,
        "limitations": [
            "Official references are not recording timestamps or visual labels",
            "Separate same-clock makes are preserved; mobile display duplicates are ignored",
            "Totals agreement does not certify footage coverage or player attribution",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--home", required=True)
    parser.add_argument("--away", required=True)
    parser.add_argument("--home-points", required=True, type=int)
    parser.add_argument("--away-points", required=True, type=int)
    parser.add_argument("--source-url")
    args = parser.parse_args()
    reference = extract_reference(args.source.read_bytes(), args.home, args.away, args.home_points, args.away_points, args.source_url)
    with args.output.open("x") as stream:
        json.dump(reference, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(f"Saved {len(reference['scoring_events'])} scoring references; no video alignment inferred")


if __name__ == "__main__":
    main()
