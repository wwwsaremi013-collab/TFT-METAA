
import json
import urllib.request
from collections import defaultdict, Counter

URL = (
    "https://api-hc.metatft.com/tft-explorer-api/recent_matches"
    "?formatnoarray=true"
    "&compact=true"
    "&queue=1100"
    "&patch=current"
    "&days=3"
    "&rank=CHALLENGER,DIAMOND,GRANDMASTER,MASTER"
    "&permit_filter_adjustment=true"
)

RANKS = {"DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"}


def fetch_data():
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "TFT-META-Research/1.0"}
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.loads(response.read().decode("utf-8"))


def get_units(player):
    raw = player.get("unit_tier_numitems") or []
    units = []

    for unit in raw:
        if isinstance(unit, str):
            parts = unit.split("_")
            if len(parts) >= 3:
                units.append("_".join(parts[:-2]))

    return sorted(set(units))


def main():
    result = fetch_data()
    players = result.get("data", [])

    matches = defaultdict(list)

    for player in players:
        rank = str(player.get("rank", "")).upper()
        if rank not in RANKS:
            continue

        match_id = player.get("match_id")
        if not match_id:
            continue

        units = get_units(player)
        if len(units) < 3:
            continue

        matches[match_id].append({
            "placement": int(player.get("placement", 8)),
            "units": units
        })

    comps = defaultdict(list)

    for match_players in matches.values():
        for player in match_players:
            key = tuple(player["units"])
            comps[key].append(player["placement"])

    output = []

    for units, placements in comps.items():
        games = len(placements)
        top4 = sum(1 for p in placements if p <= 4)
        wins = sum(1 for p in placements if p == 1)

        output.append({
            "units": list(units),
            "games": games,
            "win_rate": round(wins / games * 100, 2),
            "top4_rate": round(top4 / games * 100, 2),
            "average_placement": round(
                sum(placements) / games, 2
            )
        })

    output.sort(
        key=lambda c: (
            c["top4_rate"],
            c["win_rate"],
            -c["average_placement"],
            c["games"]
        ),
        reverse=True
    )

    report = {
        "source": "MetaTFT recent ranked matches",
        "rank_filter": sorted(RANKS),
        "unique_matches": len(matches),
        "compositions_found": len(output),
        "compositions": output[:100]
    }

    with open("meta_comps.json", "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print(json.dumps({
        "unique_matches": len(matches),
        "compositions_found": len(output),
        "output_file": "meta_comps.json"
    }, indent=2))


if __name__ == "__main__":
    main()
