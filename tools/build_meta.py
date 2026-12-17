
import json
import urllib.request
import re
import html
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]

BASE = "https://api-hc.metatft.com"
COMPS_URL = BASE + "/tft-comps-api/comps_data?queue=1100"

OPTIONAL_DATASETS = {
    "augment_tiers": BASE + "/tft-stat-api/augments_tiers",
    "meta_items": BASE + "/tft-stat-api/items?queue=1100",
}


def fetch_json(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TFT-META/1.0",
            "Accept": "application/json"
        }
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def save_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )


def fetch_optional(name, url):
    path = ROOT / (name + ".json")

    try:
        payload = fetch_json(url)
        save_json(path, payload)

        count = len(payload) if isinstance(payload, (list, dict)) else 0
        print(name + ": downloaded, records=" + str(count))

        return {"status": "ok", "file": path.name}

    except Exception as error:
        print(name + ": unavailable - " + str(error))

        if path.exists():
            path.unlink()

        return {"status": "unavailable", "error": str(error)}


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



def slug_part(value):
    text = str(value or "").lower().strip()
    # MetaTFT unit IDs include a DA_ prefix, set number and sometimes
    # cosmetic suffixes (for example DA_Seraphine19_Indie).
    text = re.sub(r"^da_", "", text)
    text = re.sub(r"19", "", text)
    text = re.sub(r"_(indie|superstartrait|unique.?trait).*", "", text)
    text = re.sub(r"\b(indie|superstartrait|unique trait)\b", " ", text)
    text = text.replace("ksante", "k-sante").replace("dr mundo", "dr-mundo")
    text = text.replace("miss fortune", "miss-fortune").replace("renata glasc", "renata-glasc")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def build_role(items):
    ids = "".join(str(x).lower() for x in (items or []))
    tank = ("gargoylestoneplate", "warmogsarmor", "spiritvisage",
            "dragonsclaw", "bramblevest", "steadfastheart", "protectorsvow",
            "crownguard", "evenshroud", "sunfirecape", "ionicspark")
    carry = ("deathblade", "infinityedge", "lastwhisper", "guinsoosrageblade",
             "jeweledgauntlet", "rabadonsdeathcap", "spearofshojin",
             "voidstaff", "bluebuff", "krakensfury", "giantslayer",
             "strikersflail", "morellonomicon", "nashorstooth",
             "handofjustice", "titansresolve")
    t = sum(x in ids for x in tank)
    d = sum(x in ids for x in carry)
    return "tank" if t >= 2 and t > d else "carry" if d >= 2 and d > t else "flex"


def fetch_noxu_augments(comp):
    # Verified recommendations transcribed from the matching live Noxu guide.
    # Keep this small and explicit rather than assigning global tier data to comps.
    verified = {
        "431005": [
            "Trade Sector", "Cooking Pot", "Trade Sector+",
            "Hold the Line", "Prismatic Ticket", "Rolling For Days",
            "Advanced Loan", "Boxing Lessons"
        ]
    }
    if str(comp.get("id")) in verified:
        return verified[str(comp.get("id"))], "https://noxutft.com/tft-comps/bodyguard-jax-seraphine"

    # Noxu publishes comp-specific augment recommendations in each guide.
    # Only import them when the candidate page can be matched to the comp.
    overrides = {
        "431000": "juggernaut-ashe-lulu",
        "431005": "bodyguard-jax-seraphine"
    }
    slug = overrides.get(str(comp.get("id")))
    if not slug:
        tags = comp.get("name_tags") or []
        trait = next((x.get("name") for x in tags if x.get("type") == "trait"), None)
        unit = next((x.get("name") for x in tags if x.get("type") == "unit"), None)
        builds = sorted(comp.get("builds") or [], key=lambda x: x.get("games", 0), reverse=True)
        carries = [x.get("champion") for x in builds if build_role(x.get("items")) == "carry"]
        primary = unit or (carries[0] if carries else (builds[0].get("champion") if builds else None))
        secondary = next((x for x in carries if x != primary), None)
        if not secondary:
            secondary = next((x.get("champion") for x in builds if x.get("champion") != primary), None)
        parts = [slug_part(x) for x in (trait, primary, secondary) if x]
        slug = "-".join(x for x in parts if x)
    if not slug:
        return [], None

    url = "https://noxutft.com/tft-comps/" + slug
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TFT-META/1.0"})
        with urllib.request.urlopen(request, timeout=25) as response:
            page = response.read().decode("utf-8", "ignore")
        title_match = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        title = html.unescape(re.sub(r"<[^>]+>", " ", title_match.group(1))).lower() if title_match else ""
        units = [slug_part(x) for x in (comp.get("units") or [])]
        if units and not any(u and u in slug_part(title) for u in units):
            return [], None

        heading = re.search(r"Augments to look for", page, re.I)
        if not heading:
            return [], url
        tail = page[heading.end():]
        next_section = re.search(r"<h[1-3]\b", tail, re.I)
        section = tail[:next_section.start()] if next_section else tail[:12000]
        names = re.findall(r"<img\b[^>]*\balt=[\"']([^\"']+)[\"']", section, re.I)
        result = []
        for name in names:
            name = html.unescape(re.sub(r"\s+", " ", name)).strip()
            if name and name.lower() not in ("image", "icon") and name not in result:
                result.append(name)
        return result, url
    except Exception as error:
        print("Noxu augment guide unavailable for", comp.get("id"), slug, str(error))
        return [], None


def enrich_composition_augments(compositions):
    enriched = 0
    for comp in compositions:
        if comp.get("augments"):
            continue
        augments, source_url = fetch_noxu_augments(comp)
        if augments:
            comp["augments"] = augments
            comp["augment_source"] = "NoxuTFT comp guide"
            comp["augment_source_url"] = source_url
            enriched += 1
        else:
            comp["augment_source"] = "unavailable"
    print("Composition augment recommendations imported from Noxu guides:", enriched)


def normalize_composition(cluster_id, cluster):
    overall = cluster.get("overall") or {}

    games = int(overall.get("count") or 0)
    average = number(overall.get("avg"))

    if games <= 0 or average is None:
        return None

    return {
        "id": str(cluster_id),
        "name": cluster.get("name_string") or str(cluster_id),
        "name_tags": cluster.get("name") or [],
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
    payload = fetch_json(COMPS_URL)

    results = payload.get("results") or {}
    data = results.get("data") or {}
    clusters = data.get("cluster_details") or {}

    if not clusters:
        raise RuntimeError("No composition clusters returned.")

    compositions = []

    for cluster_id, cluster in clusters.items():
        comp = normalize_composition(cluster_id, cluster)
        if comp:
            compositions.append(comp)

    enrich_composition_augments(compositions)

    compositions.sort(
        key=lambda comp: (
            comp["average_placement"],
            -comp["games"]
        )
    )

    optional_status = {}

    for name, url in OPTIONAL_DATASETS.items():
        optional_status[name] = fetch_optional(name, url)

    games_data = results.get("games") or {}
    overall_rows = games_data.get("Overall") or [{}]
    overall_games = overall_rows[0].get("count")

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
        "source_url": COMPS_URL,
        "tft_set": data.get("tft_set") or payload.get("tft_set"),
        "queue_id": payload.get("queue_id", 1100),
        "updated_at": updated_at,
        "rank_scope": "Not provided by source",
        "region_scope": "Not provided by source",
        "overall_games": overall_games,
        "composition_count": len(compositions),
        "optional_data": optional_status,
        "available_metrics": [
            "games",
            "average_placement",
            "item_builds",
            "leveling",
            "composition_augment_recommendations_when_available"
        ],
        "unavailable_metrics": [
            "win_rate",
            "top4_rate",
            "rank_breakdown",
            "region_breakdown"
        ],
        "compositions": compositions
    }

    save_json(ROOT / "meta_comps.json", report)

    print(json.dumps({
        "set": report["tft_set"],
        "compositions": report["composition_count"],
        "overall_games": overall_games,
        "optional_data": optional_status,
        "output": "meta_comps.json"
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
