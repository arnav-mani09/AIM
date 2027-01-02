"""Team-scoped reference lookup, not visual identity inference or roster filtering."""

import re


def canonical_number(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{1,2}", value) is None:
        raise ValueError("Jersey reference number must contain one or two ASCII digits")
    return "00" if value == "00" else str(int(value))


def roster_index(teams):
    if not isinstance(teams, dict) or not teams:
        raise ValueError("Roster reference must contain named teams")
    result = {}
    for team, players in teams.items():
        if not isinstance(team, str) or not team.strip() or team != team.strip():
            raise ValueError("Roster team must be a nonempty trimmed name")
        if not isinstance(players, list) or not players:
            raise ValueError("Roster team must contain player records")
        result[team] = {}
        names = set()
        for player in players:
            if not isinstance(player, dict):
                raise ValueError("Roster player must be a mapping")
            number = canonical_number(player.get("jersey"))
            name = player.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Roster player must have a name")
            name_key = re.sub(r"\s+", "", name).casefold()
            if number in result[team] or name_key in names:
                raise ValueError("Roster contains ambiguous player identity")
            names.add(name_key)
            result[team][number] = {"name": name, "jersey": player["jersey"]}
    return result


def lookup_reference(index, team, number):
    """Return reference context only after an explicit team and number are supplied."""
    if team is None or number is None:
        return None
    normalized = canonical_number(number)
    player = index.get(team, {}).get(normalized)
    if player is None:
        return None
    return {"team": team, "number": normalized, **player}
