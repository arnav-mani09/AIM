"""Offline, fail-closed references from classic Sidearm basketball HTML.

Official statistics are not recording-aligned labels. This module never accesses
media, performs inference, or downloads page subresources.
"""

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)
    line: int = 0

    def text(self, exclude=()):
        if set(self.attrs.get("class", "").split()) & set(exclude):
            return ""
        return " ".join(" ".join(
            child if isinstance(child, str) else child.text(exclude)
            for child in self.children
        ).split())

    def descendants(self, tag):
        for child in self.children:
            if isinstance(child, Node):
                if child.tag == tag:
                    yield child
                yield from child.descendants(tag)


class Tables(HTMLParser):
    """Capture only tables, without loading scripts, links, images or media."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            if self.stack:
                raise ValueError("Nested source tables are unsupported")
            table = Node(tag, dict(attrs), line=self.getpos()[0])
            self.tables.append(table)
            self.stack.append(table)
        elif self.stack:
            node = Node(tag, dict(attrs), line=self.getpos()[0])
            self.stack[-1].children.append(node)
            if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
                self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1].tag == tag:
            self.stack.pop()
        elif self.stack and any(node.tag == tag for node in self.stack):
            raise ValueError(f"Unclosed element inside source table: {tag}")

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].children.append(data)


def cells(row):
    return [node for node in row.children if isinstance(node, Node) and node.tag in {"td", "th"}]


def caption(table):
    values = list(table.descendants("caption"))
    return values[0].text() if len(values) == 1 else ""


def identity(table_index, row_index, row):
    return {"table_index": table_index, "row_index": row_index,
            "html_line": row.line, "html_id": row.attrs.get("id")}


def name_key(name):
    return re.sub(r"\s+", "", name).casefold()


def integer(value):
    if not re.fullmatch(r"\d+", value):
        raise ValueError(f"Expected nonnegative integer, got {value!r}")
    return int(value)


def score_cell(value):
    match = re.fullmatch(r"(\d+)(?:\s*\([+-]\d+\))?", value)
    if not match:
        raise ValueError(f"Invalid score cell: {value!r}")
    return int(match[1])


def shooting_points(stats):
    pairs = {}
    for label in ("FG", "3PT", "FT"):
        match = re.fullmatch(r"(\d+)-(\d+)", stats.get(label, ""))
        if not match or int(match[1]) > int(match[2]):
            raise ValueError(f"Invalid {label} shooting reference")
        pairs[label] = [int(match[1]), int(match[2])]
    if pairs["3PT"][0] > pairs["FG"][0]:
        raise ValueError("Three-point makes exceed field goals")
    points = 2 * pairs["FG"][0] + pairs["3PT"][0] + pairs["FT"][0]
    if integer(stats.get("PTS", "")) != points:
        raise ValueError("Box points disagree with shooting totals")
    return {"FG": pairs["FG"][0], "3PT": pairs["3PT"][0],
            "FT": pairs["FT"][0], "PTS": points}


def extract_box(tables):
    teams = {}
    for table_index, table in enumerate(tables, 1):
        if "overall-stats" not in table.attrs.get("class", "").split():
            continue
        match = re.fullmatch(r"(.+) (\d+)", caption(table))
        if not match:
            continue
        team, total = match[1], int(match[2])
        if team in teams:
            raise ValueError(f"Duplicate full-game box table for {team}")
        players, totals, keys = [], None, set()
        for row_index, row in enumerate(table.descendants("tr"), 1):
            columns = cells(row)
            if not columns or columns[0].tag == "th":
                continue
            if len(columns) < 2:
                raise ValueError("Unsupported box row")
            stats = {}
            for column in columns:
                label = column.attrs.get("data-label")
                if label:
                    if label in stats:
                        raise ValueError("Duplicate box stat column")
                    stats[label] = column.text()
            name = columns[1].text(exclude=("mobile-jersey-number",))
            if name == "Totals":
                if totals is not None:
                    raise ValueError("Duplicate totals row")
                totals = {"stats": stats, "source_row": identity(table_index, row_index, row)}
            elif columns[0].text() == "TM" or name.casefold() == "team":
                continue
            else:
                jersey = columns[0].text()
                if not re.fullmatch(r"\d{1,2}", jersey) or not name:
                    raise ValueError("Unreliable player name or jersey")
                key = name_key(name)
                if key in keys or any(player["jersey"] == jersey for player in players):
                    raise ValueError("Ambiguous player identity in box")
                keys.add(key)
                players.append({"name": name, "jersey": jersey, "stats": stats,
                                "source_row": identity(table_index, row_index, row)})
        if totals is None or not players:
            raise ValueError("Missing full-game box totals or players")
        totals_makes = shooting_points(totals["stats"])
        player_makes = [shooting_points(player["stats"]) for player in players]
        if totals_makes["PTS"] != total or any(
            sum(player[label] for player in player_makes) != totals_makes[label]
            for label in totals_makes
        ):
            raise ValueError("Player shooting totals disagree with team box")
        teams[team] = {"total": total, "players": players, "totals": totals}
    if len(teams) != 2:
        raise ValueError("Expected exactly two full-game team boxes")
    return teams


def extract_period_scores(tables, teams):
    summaries = [table for table in tables if caption(table) in {"Team Score By Half", "Team Score By Period"}]
    if len(summaries) != 1:
        raise ValueError("Expected one official period-score table")
    summary = {}
    for row in summaries[0].descendants("tr"):
        columns = cells(row)
        if not columns or columns[0].tag == "th":
            continue
        names = {team for team in teams if columns[0].text() == team or any(
            span.text() == team for span in columns[0].descendants("span"))}
        if len(names) != 1:
            raise ValueError("Ambiguous summary team")
        team = names.pop()
        values = [column.text() for column in columns[1:]]
        numeric = []
        for value in values:
            if not re.fullmatch(r"\d+", value):
                break
            numeric.append(int(value))
        if team in summary or len(numeric) < 2:
            raise ValueError("Invalid summary row")
        periods, total = numeric[:-1], numeric[-1]
        if sum(periods) != total or total != teams[team]["total"]:
            raise ValueError("Period summary disagrees with box total")
        summary[team] = periods
    if set(summary) != set(teams) or len({len(values) for values in summary.values()}) != 1:
        raise ValueError("Incomplete period summary")
    return summary


def parse_reference(raw, source_url=None, expected_period_scores=None):
    """Parse bytes; reject unsupported layouts and inconsistent scoring references."""
    parser = Tables()
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    if parser.stack:
        raise ValueError("Unclosed source table")
    teams = extract_box(parser.tables)
    summary = extract_period_scores(parser.tables, teams)
    if expected_period_scores is not None and summary != expected_period_scores:
        raise ValueError("Official period scores disagree with requested game")
    play_tables = [(index, table) for index, table in enumerate(parser.tables, 1)
                   if "play-by-play" in table.attrs.get("class", "").split()]
    if len(play_tables) != len(next(iter(summary.values()))):
        raise ValueError("Missing or duplicate play-by-play periods")
    events, period_totals, running = [], [], dict.fromkeys(teams, 0)
    player_scoring = {(team, name_key(player["name"])): dict.fromkeys(("FG", "3PT", "FT", "PTS"), 0)
                      for team, box in teams.items() for player in box["players"]}
    for period, (table_index, table) in enumerate(play_tables, 1):
        headers = [cells(row) for row in table.descendants("tr") if cells(row) and cells(row)[0].tag == "th"]
        if len(headers) != 1 or len(headers[0]) != 9:
            raise ValueError("Unsupported desktop play-by-play header")
        away, home = headers[0][1].text(), headers[0][5].text()
        if {away, home} != set(teams):
            raise ValueError("Play-by-play team headers disagree with box")
        period_label = caption(table)
        ordinal = re.fullmatch(r"Play By Play - (\d+)(?:st|nd|rd|th) (?:Half|Period|Quarter)", period_label, re.I)
        if not ordinal or int(ordinal[1]) != period:
            raise ValueError("Unsupported or out-of-order play-by-play period")
        clock, clock_source, previous_seconds = None, None, None
        points_this_period = dict.fromkeys(teams, 0)
        for row_index, row in enumerate(table.descendants("tr"), 1):
            columns = cells(row)
            if not columns or columns[0].tag == "th":
                continue
            if len(columns) != 9:
                raise ValueError("Unsupported desktop event layout; expected nine cells")
            values = [column.text() for column in columns]
            source_row = identity(table_index, row_index, row)
            event_id = f"table-{table_index}-row-{row_index}"
            raw_clock = values[0]
            if raw_clock != "--":
                if not re.fullmatch(r"\d{1,2}:[0-5]\d", raw_clock):
                    raise ValueError("Invalid event clock")
                minutes, seconds = map(int, raw_clock.split(":"))
                clock_seconds = minutes * 60 + seconds
                if previous_seconds is not None and clock_seconds > previous_seconds:
                    raise ValueError("Clock increases within a period")
                previous_seconds = clock_seconds
                clock, clock_source = raw_clock, event_id
            elif clock is None:
                raise ValueError("Cannot inherit clock across period boundary")
            descriptions = [(away, values[1]), (home, values[5])]
            descriptions = [(team, description) for team, description in descriptions if description]
            if len(descriptions) != 1:
                raise ValueError("Missing or ambiguous desktop event")
            team, description = descriptions[0]
            action, separator, remainder = description.partition(" by ")
            player_name = remainder.split("(", 1)[0].strip() if separator else None
            matches = [player for player in teams[team]["players"]
                       if player_name and name_key(player["name"]) == name_key(player_name)]
            player = matches[0] if len(matches) == 1 else None
            points = 0
            if description.startswith("GOOD "):
                point_match = re.fullmatch(r"GOOD (FT|3PTR|LAYUP|JUMPER|DUNK|TIPIN)", action)
                if not point_match or player is None:
                    raise ValueError("Unrecognized scoring action or unmatched scoring player")
                shot_type = point_match[1]
                points = 1 if shot_type == "FT" else 3 if shot_type == "3PTR" else 2
                counts = player_scoring[(team, name_key(player["name"]))]
                counts["PTS"] += points
                counts["FT" if shot_type == "FT" else "FG"] += 1
                if shot_type == "3PTR":
                    counts["3PT"] += 1
                running[team] += points
                points_this_period[team] += points
            if values[2] or values[4] or points:
                after = {away: score_cell(values[2]), home: score_cell(values[4])}
                if after != running:
                    raise ValueError(f"Score progression disagrees at {event_id}")
            events.append({"reference_id": event_id, "period": period,
                           "period_label": period_label, "raw_clock": raw_clock,
                           "clock": clock, "clock_inherited": raw_clock == "--",
                           "clock_source_reference_id": clock_source, "team": team,
                           "player_name_raw": player_name,
                           "player": {"name": player["name"], "jersey": player["jersey"]} if player else None,
                           "player_match": "exact_normalized_name" if player else "unmatched_or_team_action",
                           "action": action, "description": description, "points": points,
                           "score_after": dict(running), "source_row": source_row,
                           "source_cells": values})
        if points_this_period != {team: scores[period - 1] for team, scores in summary.items()}:
            raise ValueError("Scoring makes disagree with period summary")
        period_totals.append(points_this_period)
    if running != {team: box["total"] for team, box in teams.items()}:
        raise ValueError("Scoring makes disagree with final score")
    for team, box in teams.items():
        for player in box["players"]:
            if player_scoring[(team, name_key(player["name"]))] != shooting_points(player["stats"]):
                raise ValueError(f"Play-by-play scoring disagrees with player box: {team} {player['name']}")
    return {"schema_version": 1, "source": {"url": source_url,
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
            "usage": "development_exposed_official_reference_not_recording_aligned_not_true_labels",
            "recording_aligned": False, "untouched_holdout": False,
            "teams": teams, "period_scores": summary, "events": events,
            "reconciliation": {"status": "passed", "final_scores": running,
                               "period_scoring_makes": period_totals,
                               "player_shooting_makes_and_points": "passed",
                               "non_scoring_box_stats": "extracted_not_reconciled"}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--source-url")
    parser.add_argument("--expected-period-scores", help='JSON, e.g. {"Calvin":[38,32],"Trine":[17,36]}')
    args = parser.parse_args()
    result = parse_reference(args.html.read_bytes(), args.source_url,
                             json.loads(args.expected_period_scores) if args.expected_period_scores else None)
    descriptor = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        json.dump(result, output, indent=2, ensure_ascii=False)
        output.write("\n")
    print(json.dumps({"events": len(result["events"]), "reconciliation": result["reconciliation"]}))


if __name__ == "__main__":
    main()
