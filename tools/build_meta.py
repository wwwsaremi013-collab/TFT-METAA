
import json
import urllib.request
from collections import Counter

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

def main():
    request = urllib.request.Request(
        URL,
        headers={"User-Agent": "TFT-META-Research/1.0"}
    )

    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.loads(response.read().decode("utf-8"))

    games = result.get("data", [])

    rank_counts = Counter()
    augment_records = 0
    total_records = 0

    for player in games:
        rank = str(player.get("rank", "")).upper()

        if rank not in {
            "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"
        }:
            continue

        total_records += 1
        rank_counts[rank] += 1

        augments = player.get("augments")

        if augments:
            augment_records += 1

    report = {
        "source": "MetaTFT",
        "rank_filter": [
            "DIAMOND",
            "MASTER",
            "GRANDMASTER",
            "CHALLENGER"
        ],
        "records_checked": total_records,
        "records_with_augments": augment_records,
        "rank_counts": dict(rank_counts),
        "augment_data_available": augment_records > 0
    }

    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
