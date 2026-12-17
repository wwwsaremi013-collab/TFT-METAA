
import json
import urllib.request
from pathlib import Path
from datetime import datetime, timezone

URL = (
    "https://api-hc.metatft.com/tft-comps-api/"
    "comps_data?queue=1100"
)

OUTPUT = Path(__file__).resolve().parents[1] / "meta_comps.json"


def fetch_data():
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "TFT-META/1.0"}
    )

    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def split_ids(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if x]

    if isinstance(value, str):
        return [x.strip() for x in value.split(",") if x.strip()]

    return []


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_builds(raw_builds):
    result = []

    for build in raw_builds or []:
        result.append({
            "champion": build.get("unit"),
            "items": split_ids(build.get("buildName")),
            "games": int(build.get("count") or 0),
            "average_placement": number(build.get("avg")),
            "score": number(build.get("score"))
        })

    return result


def normalize_items(cluster):
    source = cluster.get("top_itemNames") or []

    if source:
        return [
            {
                "id": item.get("itemNames"),
                "games": int(item.get("count") or 0),
                "average_placement": number(item.get("avg")),
                "pick_rate": number(item.get("pcnt"))
            }
            for item in source
            if item.get("itemNames")
        ]

    fallback = cluster.get("build_items") or {}

    return [
        {
            "id": item_id,
            "games": int(item.get("count") or 0),
            "average_placement": number(item.get("avg")),
            "pick_rate": number(item.get("pcnt"))
        }
        for item_id, item in sorted(
            fallback.items(),
            key=lambda pair: pair[1].get("count", 0),
            reverse=True
        )
    ]


def normalize_composition(cluster_id, cluster):
    overall = cluster.get("overall") or {}

    games = int(overall.get("count") or 0)
    average = number(overall.get("avg"))

    if games <= 0 or average is None:
        return None

    names = cluster.get("name") or []

    return {
        "id": str(cluster_id),
        "name": cluster.get("name_string") or str(cluster_id),
        "name_tags": names,
        "units": split_ids(cluster.get("units_string")),
        "traits": split_ids(cluster.get("traits_string")),
        "games": games,
        "average_placement": average,
        "win_rate": None,
        "top4_rate": None,
        "builds": normalize_builds(cluster.get("builds")),
        "top_items": normalize_items(cluster),
        "augments": cluster.get("top_augments") or [],
        "headliners": cluster.get("top_headliner") or [],
        "star_units": cluster.get("stars") or [],
        "four_star_units": cluster.get("stars_4") or [],
        "leveling": cluster.get("levelling"),
        "trends": cluster.get("trends") or [],
        "difficulty": number(cluster.get("difficulty"))
    }


def main():
    payload = fetch_data()

    results = payload.get("results") or {}
    data = results.get("data") or {}

    clusters = data.get("cluster_details") or {}

    if not clusters:
        raise RuntimeError(
            "MetaTFT returned no composition clusters."
        )

    compositions = []

    for cluster_id, cluster in clusters.items():
        comp = normalize_composition(cluster_id, cluster)

        if comp:
            compositions.append(comp)

    compositions.sort(
        key=lambda comp: (
            comp["average_placement"],
            -comp["games"]
        )
    )

    overall_games = (
        (results.get("games") or {})
        .get("Overall", [{}])[0]
        .get("count")
    )

    updated = payload.get("updated")
    updated_at = None

    if updated:
        updated_at = datetime.fromtimestamp(
            updated / 1000,
            tz=timezone.utc
        ).isoformat()

    report = {
        "schema_version": 2,
        "source": "MetaTFT community composition data",
        "source_url": URL,
        "tft_set": payload.get("tft_set") or data.get("tft_set"),
        "queue_id": payload.get("queue_id", 1100),
        "updated_at": updated_at,
        "rank_scope": "Not provided by source",
        "region_scope": "Not provided by source",
        "overall_games": overall_games,
        "composition_count": len(compositions),
        "available_metrics": [
            "games",
            "average_placement",
            "item_builds",
            "leveling"
        ],
        "unavailable_metrics": [
            "win_rate",
            "top4_rate",
            "rank_breakdown",
            "region_breakdown"
        ],
        "compositions": compositions
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", encoding="utf-8") as file:
        json.dump(
            report,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(json.dumps({
        "set": report["tft_set"],
        "compositions": report["composition_count"],
        "overall_games": overall_games,
        "output": str(OUTPUT),
        "rank_scope": report["rank_scope"]
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
