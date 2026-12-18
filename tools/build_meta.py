
import json
from concurrent.futures import ThreadPoolExecutor
import urllib.request
import re
import html
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]  # repository root for generated datasets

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

        # Keep the last known-good dataset. Do not delete it on a temporary
        # upstream outage; the app can continue serving this cached snapshot.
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


NOXU_GUIDE_CATALOG = None

def fetch_noxu_catalog():
    global NOXU_GUIDE_CATALOG
    if NOXU_GUIDE_CATALOG is not None:
        return NOXU_GUIDE_CATALOG
    NOXU_GUIDE_CATALOG = []
    url = "https://noxutft.com/tft-comps"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TFT-META/1.0"})
        with urllib.request.urlopen(request, timeout=40) as response:
            page = response.read().decode("utf-8", "ignore")
        slugs = sorted(set(re.findall(r"href=['\"]/(?:tft-comps)/([a-z0-9-]+)", page, re.I)))
        print("Noxu guide index entries:", len(slugs))
        for slug in slugs:
            NOXU_GUIDE_CATALOG.append((slug, "https://noxutft.com/tft-comps/" + slug))
    except Exception as error:
        print("Noxu guide index unavailable:", str(error))
    return NOXU_GUIDE_CATALOG


def parse_noxu_augments(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 TFT-META/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        page = response.read().decode("utf-8", "ignore")

    # Final winning-board positions.
    board = []
    figures = re.findall(r'<figure class="tft-board".*?</figure>', page, re.I | re.S)
    if figures:
        figure = figures[0]
        cells = re.findall(r'<div class="tft-cell" style="([^"]*)"[^>]*>(.*?)(?=<div class="tft-cell"|</div>\s*</div>\s*</div>)', figure, re.I | re.S)
        for style, body in cells:
            left = re.search(r'left:\s*([0-9.]+)%', style)
            top = re.search(r'top:\s*([0-9.]+)%', style)
            champion = re.search(r'data-tt="champ:([^"]+)"', body, re.I)
            if not (left and top and champion):
                continue
            items = re.findall(r'data-tt="item:([^"]+)"', body, re.I)
            alt = re.search(r'<img class="tft-hex-img"[^>]*alt="([^"]+)"', body, re.I)
            stars = re.search(r'class="tft-stars"[^>]*>(.*?)</span>', body, re.I | re.S)
            board.append({
                "champion": html.unescape(champion.group(1)),
                "name": html.unescape(alt.group(1)) if alt else champion.group(1),
                "x": float(left.group(1)),
                "y": float(top.group(1)),
                "items": items,
                "stars": len(re.sub(r"<[^>]+>", "", stars.group(1))) if stars else 1
            })

    # Noxu embeds recorded boards by level in its application/json payload.
    # Each unit row is [champion_index, row, column, star_code, item_index...].
    level_boards = {}
    lvp_start = page.find("data-lvp-data")
    if lvp_start >= 0:
        try:
            lvp_open = page.find(">", lvp_start) + 1
            lvp_end = page.find("</script>", lvp_open)
            payload = json.loads(page[lvp_open:lvp_end])
            champions = payload.get("c") or []
            items = payload.get("i") or []
            variants = payload.get("v") or {}
            grouped = {}
            for variant_key, variant in variants.items():
                try:
                    level = int(float(variant_key))
                except (TypeError, ValueError):
                    continue
                if level < 4 or level > 10:
                    continue
                grouped.setdefault(level, []).append((variant_key, variant))

            for level, options in grouped.items():
                # Prefer the variant with the largest recorded sample.
                variant_key, variant = max(
                    options,
                    key=lambda pair: (
                        int((pair[1] or {}).get("g") or 0),
                        1 if pair[0] == str(level) else 0
                    )
                )
                units = []
                for unit in (variant or {}).get("u") or []:
                    if len(unit) < 4:
                        continue
                    try:
                        champion_index, row, column, star_code = [int(value) for value in unit[:4]]
                        champion = champions[champion_index]
                    except (IndexError, TypeError, ValueError):
                        continue
                    if row < 1 or row > 4 or column < 1 or column > 7:
                        continue
                    item_ids = []
                    for item_index in unit[4:]:
                        try:
                            item_ids.append(items[int(item_index)][0])
                        except (IndexError, TypeError, ValueError):
                            continue
                    # Noxu's hex rows alternate by half a cell.
                    x = (column - 1) * 13.333333 + (6.666667 if row % 2 else 0)
                    y = (4 - row) * 20.1064 + 5.792
                    units.append({
                        "champion": champion[0],
                        "name": champion[1],
                        "x": round(x, 4),
                        "y": round(y, 4),
                        "items": item_ids[:3],
                        "stars": 3 if star_code == 1 else (2 if star_code == 2 else 1)
                    })
                if units:
                    level_boards[str(level)] = {
                        "units": units,
                        "win_rate": (variant or {}).get("w"),
                        "average_placement": (variant or {}).get("a"),
                        "games": (variant or {}).get("g"),
                        "variant": variant_key
                    }
        except Exception as error:
            print("Noxu level-board data parse failed", url, str(error))

    headings = list(re.finditer(r"Augments to look for", page, re.I))
    result = []
    if headings:
        tail = page[headings[-1].end():]
        next_section = re.search(r"<h[1-3]\b", tail, re.I)
        section = tail[:next_section.start()] if next_section else tail[:16000]
        names = re.findall(r"<span(?:\s[^>]*)?>([^<]+)</span>", section, re.I)
        for name in names:
            name = html.unescape(re.sub(r"\s+", " ", name)).strip()
            if name and name.lower() not in ("image", "icon", "augments chapter") and name not in result:
                result.append(name)
    if not result:
        late_sections = list(re.finditer(r"Augments:\s*([^<]+)", page, re.I))
        for late in reversed(late_sections):
            text = html.unescape(re.sub(r"\s+", " ", late.group(1))).strip()
            examples = re.search(r"such as\s+(.+?)(?:\.|$)", text, re.I)
            if examples:
                for name in re.split(r",\s*|\s+and\s+", examples.group(1).strip()):
                    name = name.strip(" .;")
                    if name and name not in result:
                        result.append(name)
                if result:
                    break
    return result, board, level_boards

def fetch_noxu_augments(comp):
    tags = comp.get("name_tags") or []
    primary_raw = next((x.get("name") for x in tags if x.get("type") == "unit"), None)
    primary = slug_part(primary_raw).replace("-", "") if primary_raw else ""
    trait_values = [x.get("name") for x in tags if x.get("type") == "trait"]
    trait_values.extend(comp.get("traits") or [])
    traits = []
    for value in trait_values:
        key = slug_part(value).replace("-", "")
        if key and key not in traits:
            traits.append(key)
    builds = sorted(comp.get("builds") or [], key=lambda x: x.get("games", 0), reverse=True)
    build_keys = []
    for build in builds[:8]:
        key = slug_part(build.get("champion")).replace("-", "")
        if key and key not in [x[0] for x in build_keys]:
            build_keys.append((key, int(build.get("games") or 0)))
    candidates = []
    for slug, url in fetch_noxu_catalog():
        compact = slug.replace("-", "")
        if primary and primary not in compact:
            continue
        matched = [(key, games) for key, games in build_keys if key in compact]
        trait_hits = [trait for trait in traits if len(trait) >= 4 and trait in compact]
        if len(matched) < 2 and not (len(matched) >= 1 and trait_hits):
            continue
        score = sum(min(games, 100000) for _, games in matched)
        score += len(trait_hits) * 50000
        # Prefer the guide whose slug names the headline carry first.
        score -= compact.find(primary) * 10 if primary else 0
        candidates.append((score, len(matched), slug, url))
    if not candidates:
        print("No confident Noxu guide for", comp.get("id"), comp.get("name"))
        return [], None, [], {}
    candidates.sort(reverse=True)
    best = candidates[0]
    if len(candidates) > 1 and candidates[1][:2] == best[:2] and candidates[1][0] == best[0]:
        print("Ambiguous Noxu guide for", comp.get("id"), [x[2] for x in candidates[:3]])
        return [], None, [], {}
    _, _, slug, url = best
    try:
        augments, board, level_boards = parse_noxu_augments(url)
        if not augments:
            print("No augment section in Noxu guide", slug)
            return [], url, board, level_boards
        print("Matched Noxu guide", comp.get("id"), "->", slug, "(", len(augments), "augments,", len(board), "board units )")
        return augments, url, board, level_boards
    except Exception as error:
        print("Noxu augment guide unavailable for", comp.get("id"), slug, str(error))
        return [], None, [], {}

def heuristic_composition_augments(comp):
    # Explicit fallback only when no comp-specific Noxu recommendations exist.
    # These are trait/playstyle heuristics, not measured comp performance.
    trait_keys = [slug_part(x).replace("-", "") for x in (comp.get("traits") or [])]
    mapping = {
        "bodyguard": ["DA_BodyguardTraining"],
        "truedamage": ["DA_TrueDamage19_PainIntoPassion"],
        "kda": ["DA_KDA19_RunningWild", "DA_KDA19_StarPower"],
        "renegade": ["DA_Renegade19_HighRolling"],
        "swiftstriker": ["DA_Swiftstriker19_DeathByAThousandCuts"],
        "oceansong": ["DA_19_OceanSongCrown", "DA_Oceansong19_EconAugment"],
        "manager": ["DA_Augment19_Manager_StakeholderMeeting"],
        "pentakill": ["DA_Pentakill19_GatheringStorm"],
        "jazz": ["DA_Jazz19_DigOnThis"],
        "choreographer": ["DA_Choreographer19_DanceParty"],
        "ionicspark": ["DA_IonicSpark19_LightUpTheSky", "DA_IonicSpark19_OurHeartsAligned"],
        "heartsteel": ["DA_Augment19_Heartsteel_BigSolo", "DA_Augment19_Heartsteel_SmallSquad"],
    }
    result = []
    for trait, augments in mapping.items():
        if any(trait in key for key in trait_keys):
            result.extend(augments)
    unit_count = len(comp.get("units") or [])
    if unit_count <= 7:
        result.extend(["DA_RollingForDays", "DA_PrismaticTicket", "DA_PatienceIsAVirtue"])
    else:
        result.extend(["DA_EpicRolldown", "DA_HoldTheLine"])
    if len(comp.get("traits") or []) >= 6:
        result.append("DA_TheTraitTree")
    return list(dict.fromkeys(result))[:6]


def enrich_composition_augments(compositions):
    enriched = 0
    heuristic = 0
    pending = [comp for comp in compositions if not comp.get("augments")]
    # Load the index once, then fetch matched guides concurrently to keep CI fast.
    fetch_noxu_catalog()
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(fetch_noxu_augments, pending))
    for comp, (augments, source_url, board, level_boards) in zip(pending, results):
        if board:
            comp["noxu_board"] = board
        if level_boards:
            comp["noxu_level_boards"] = level_boards
        if source_url:
            comp["noxu_guide_url"] = source_url
        if augments:
            comp["augments"] = augments
            comp["augment_source"] = "NoxuTFT comp guide"
            comp["augment_source_url"] = source_url
            enriched += 1
        else:
            fallback = heuristic_composition_augments(comp)
            if fallback:
                comp["augments"] = fallback
                comp["augment_source"] = "heuristic"
                comp["augment_source_detail"] = "Trait and composition-size heuristic; not measured comp-specific performance"
                heuristic += 1
            else:
                comp["augment_source"] = "unavailable"
    level_board_count = sum(1 for comp in compositions if comp.get("noxu_level_boards"))
    print("Compositions with recorded level boards:", level_board_count)
    print("Composition augment recommendations imported from Noxu guides:", enriched)
    print("Heuristic augment suggestions added for compositions without guide data:", heuristic)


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
            "composition_augment_recommendations_with_source_labels"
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
