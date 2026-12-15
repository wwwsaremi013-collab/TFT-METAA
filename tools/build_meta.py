import json
import urllib.request
from collections import defaultdict, Counter

URL = (
    "https://api-hc.metatft.com/tft-explorer-api/recent_matches"
    "?formatnoarray=true"
    "&compact=true"
    "&queue=1100"
    "&patch=current"
    "&days=14"
    "&rank=CHALLENGER,DIAMOND,GRANDMASTER,MASTER"
    "&permit_filter_adjustment=true"
)

RANKS = {"DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"}
MIN_GAMES = 20
SIMILARITY_THRESHOLD = 0.72


def fetch_data():
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "TFT-META-Research/1.0"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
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


def similarity(a, b):
    a = set(a)
    b = set(b)

    if not a or not b:
        return 0

    return len(a & b) / len(a | b)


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

        try:
            placement = int(player.get("placement", 8))
        except (TypeError, ValueError):
            continue

        if placement < 1 or placement > 8:
            continue

        matches[match_id].append({
            "units": units,
            "placement": placement
        })

    exact_boards = defaultdict(list)

    for match_players in matches.values():
        for player in match_players:
            key = tuple(player["units"])
            exact_boards[key].append(player["placement"])

    boards = sorted(
        exact_boards.items(),
        key=lambda item: len(item[1]),
        reverse=True
    )

    clusters = []

    for units, placements in boards:
        best_cluster = None
        best_score = 0

        for cluster in clusters:
            score = similarity(units, cluster["representative"])

            if score >= SIMILARITY_THRESHOLD and score > best_score:
                best_score = score
                best_cluster = cluster

        if best_cluster is None:
            clusters.append({
                "representative": list(units),
                "boards": [(list(units), placements)]
            })
        else:
            best_cluster["boards"].append((list(units), placements))

    output = []

    for cluster in clusters:
        all_placements = []
        unit_counts = Counter()

        for units, placements in cluster["boards"]:
            all_placements.extend(placements)
            unit_counts.update(units)

        games = len(all_placements)

        if games < MIN_GAMES:
            continue

        top4 = sum(1 for p in all_placements if p <= 4)
        wins = sum(1 for p in all_placements if p == 1)

        core_units = [
            unit for unit, count in unit_counts.items()
            if count / len(cluster["boards"]) >= 0.6
        ]

        output.append({
            "units": sorted(core_units),
            "games": games,
            "win_rate": round(wins / games * 100, 2),
            "top4_rate": round(top4 / games * 100, 2),
            "average_placement": round(
                sum(all_placements) / games, 2
            )
        })

    output.sort(
        key=lambda c: (
            c["top4_rate"] * 0.5
            + c["win_rate"] * 0.2
            + (9 - c["average_placement"]) * 10 * 0.3
        ),
        reverse=True
    )

    report = {
        "source": "MetaTFT recent ranked matches",
        "rank_filter": sorted(RANKS),
        "minimum_games": MIN_GAMES,
        "unique_matches": len(matches),
        "compositions_found": len(output),
        "compositions": output
    }

    with open("meta_comps.json", "w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)

    print(json.dumps({
        "unique_matches": len(matches),
        "compositions_found": len(output),
        "minimum_games": MIN_GAMES,
        "output_file": "meta_comps.json"
    }, indent=2))


if __name__ == "__main__":
    main()
