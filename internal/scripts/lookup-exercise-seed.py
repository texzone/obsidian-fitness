#!/usr/bin/env python3
"""
Obsidian Fit — Text-Only Exercise Seed Lookup CLI

Fetches and caches text-only exercise metadata from:
  1. hasaneyldrm/exercises-dataset (data/exercises.json — MIT license for text/metadata only)
  2. yuhonas/free-exercise-db (dist/exercises.json — Unlicense / Public Domain)

NEVER downloads, caches, or emits any third-party images, GIFs, or video URLs.
Searches both datasets by keyword and generates a clean Obsidian Fit v1.1.0
starter exercise JSON template for chat-driven catalog additions.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

EXERCISES_DATASET_URL = (
    "https://raw.githubusercontent.com/hasaneyldrm/exercises-dataset/main/data/exercises.json"
)
FREE_EXERCISE_DB_URL = (
    "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/dist/exercises.json"
)
DEFAULT_CACHE_DIR = Path(
    os.environ.get("OBSIDIAN_FIT_SEED_CACHE", Path.home() / ".cache" / "obsidian-fit-seeds")
)

NOISE_PATTERNS = [
    re.compile(r"\((?:male|female)\)", re.IGNORECASE),
    re.compile(r"\bv\.\s*\d+\b", re.IGNORECASE),
    re.compile(r"\((?:back pov|side pov|front pov)\)", re.IGNORECASE),
]

TARGET_TO_OBSIDIAN = {
    "pectorals": ("chest", "pectorals"),
    "chest": ("chest", "pectorals"),
    "upper chest": ("chest", "upper-chest"),
    "lats": ("back", "lats"),
    "upper back": ("back", "upper-back"),
    "middle back": ("back", "upper-back"),
    "traps": ("back", "upper-back"),
    "spine": ("back", "lower-back"),
    "lower back": ("back", "lower-back"),
    "biceps": ("biceps", "biceps"),
    "forearms": ("biceps", "biceps"),
    "triceps": ("triceps", "triceps"),
    "delts": ("shoulders", "anterior-delts"),
    "shoulders": ("shoulders", "anterior-delts"),
    "quads": ("quads-glutes", "quads"),
    "quadriceps": ("quads-glutes", "quads"),
    "glutes": ("quads-glutes", "glutes"),
    "abductors": ("quads-glutes", "glutes"),
    "adductors": ("quads-glutes", "quads"),
    "hamstrings": ("hamstrings-calves", "hamstrings"),
    "calves": ("hamstrings-calves", "calves"),
    "abs": ("core", "abs"),
    "abdominals": ("core", "abs"),
    "obliques": ("core", "obliques"),
}

EQUIPMENT_MAP = {
    "cable": "cable",
    "dumbbell": "dumbbell",
    "barbell": "barbell",
    "ez barbell": "barbell",
    "e-z curl bar": "barbell",
    "olympic barbell": "barbell",
    "smith machine": "smith-machine",
    "leverage machine": "machine",
    "sled machine": "machine",
    "machine": "machine",
    "assisted": "machine",
    "body weight": "bodyweight",
    "body only": "bodyweight",
    "stability ball": "bodyweight",
    "exercise ball": "bodyweight",
    "bench": "bench",
}

SECONDARY_CLEAN_MAP = {
    "shoulders": "Anterior Deltoids",
    "deltoids": "Anterior Deltoids",
    "delts": "Anterior Deltoids",
    "rear deltoids": "Rear Deltoids",
    "triceps": "Triceps",
    "biceps": "Biceps",
    "forearms": "Forearms",
    "lats": "Lats",
    "middle back": "Mid-Back",
    "upper back": "Upper Back",
    "lower back": "Lower Back",
    "trapezius": "Upper Traps",
    "traps": "Upper Traps",
    "rhomboids": "Rhomboids",
    "chest": "Chest",
    "pectorals": "Chest",
    "abdominals": "Core",
    "abs": "Core",
    "core": "Core",
    "obliques": "Obliques",
    "quadriceps": "Quadriceps",
    "quads": "Quadriceps",
    "hamstrings": "Hamstrings",
    "glutes": "Glutes",
    "calves": "Calves",
    "hip flexors": "Hip Flexors",
    "adductors": "Adductors",
    "abductors": "Outer Hip Stabilizers",
}

IGNORE_SECONDARY = {"wrists", "hands", "ankles", "shins", "groin", "feet", "neck"}

STOPWORDS = {"the", "a", "an", "with", "on", "of", "to", "in", "for", "and", "or", "at"}
GENERIC_MODIFIERS = {
    "cable", "dumbbell", "barbell", "machine", "smith", "band", "kettlebell",
    "lever", "sled", "seated", "standing", "lying", "incline", "decline", "flat",
    "single", "one", "two", "arm", "leg", "wide", "close", "grip", "rope", "bar",
    "bodyweight", "weighted", "assisted", "alternating", "reverse", "overhead",
}


def clean_text(text: str) -> str:
    s = text.replace("в°", "°")
    for pat in NOISE_PATTERNS:
        s = pat.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def slugify(text: str) -> str:
    s = clean_text(text).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def title_case(text: str) -> str:
    words = clean_text(text).split()
    acronyms = {"ez", "rdl", "db", "bb", "v-bar", "t-bar", "ohp"}
    out = []
    for w in words:
        lw = w.lower()
        if lw in acronyms:
            out.append(lw.upper() if lw != "v-bar" else "V-Bar")
        elif "-" in w:
            out.append("-".join(p.capitalize() for p in w.split("-")))
        else:
            out.append(w.capitalize())
    return " ".join(out)


def tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", clean_text(text).lower()))
    return tokens - STOPWORDS


def fetch_or_load_json(url: str, cache_path: Path, refresh: bool = False) -> list[dict[str, Any]]:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists() and not refresh:
        with cache_path.open("r", encoding="utf-8") as f:
            return json.load(f)

    req = urllib.request.Request(url, headers={"User-Agent": "obsidian-fit-seed-lookup/1.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)

    # Strip all media fields before writing cache so third-party media refs are never retained
    sanitized: list[dict[str, Any]] = []
    for rec in data:
        clean_rec = {
            k: v
            for k, v in rec.items()
            if k not in {"image", "images", "gif_url", "media_id", "video", "videos"}
        }
        sanitized.append(clean_rec)

    with cache_path.open("w", encoding="utf-8") as f:
        json.dump(sanitized, f, ensure_ascii=False)
    return sanitized


def score_match(query: str, name: str, extra_fields: list[str]) -> float:
    q_clean = clean_text(query).lower()
    n_clean = clean_text(name).lower()
    q_toks = tokenize(q_clean)
    n_toks = tokenize(n_clean)
    if not q_toks or not n_toks:
        return 0.0

    # Movement tokens (non-equipment/posture words) carry much higher semantic weight
    q_core = q_toks - GENERIC_MODIFIERS
    weighted_total = sum(2.5 if t in q_core else 1.0 for t in q_toks)
    weighted_hits = 0.0
    matched_core = 0
    for qt in q_toks:
        w = 2.5 if qt in q_core else 1.0
        if qt in n_toks:
            weighted_hits += w
            if qt in q_core:
                matched_core += 1
        elif len(qt) >= 4 and any(
            abs(len(nt) - len(qt)) <= 2 and (nt.startswith(qt) or qt.startswith(nt))
            for nt in n_toks
            if len(nt) >= 4
        ):
            weighted_hits += w * 0.85
            if qt in q_core:
                matched_core += 1

    if weighted_hits == 0.0:
        return 0.0

    # If the query names a movement (e.g. "pullover" in "cable pullover") and the candidate misses it,
    # heavily discount pure equipment-only coincidences like "cable crunch".
    if q_core and matched_core == 0:
        return round(0.15 * (weighted_hits / weighted_total), 4)

    recall = weighted_hits / weighted_total
    overlap_count = len(q_toks & n_toks)
    precision = overlap_count / len(n_toks)
    score = 0.70 * recall + 0.30 * precision

    if q_clean == n_clean:
        score += 1.0
    elif q_clean in n_clean:
        score += 0.35

    extra_toks = set()
    for field in extra_fields:
        extra_toks |= tokenize(field)
    extra_hits = len((q_toks - n_toks) & extra_toks)
    if extra_hits:
        score += 0.15 * (extra_hits / len(q_toks))

    return round(score, 4)


def search_exercises_dataset(
    records: list[dict[str, Any]], query: str, limit: int
) -> list[dict[str, Any]]:
    seen_names: set[str] = set()
    scored = []
    for rec in records:
        cleaned = clean_text(rec.get("name", ""))
        key = cleaned.lower()
        if not key or key in seen_names:
            continue
        extras = [
            str(rec.get("equipment", "")),
            str(rec.get("target", "")),
            str(rec.get("body_part", "")),
        ]
        s = score_match(query, cleaned, extras)
        if s >= 0.30:
            seen_names.add(key)
            steps_en = []
            inst_steps = rec.get("instruction_steps")
            if isinstance(inst_steps, dict):
                steps_en = [str(x).strip() for x in inst_steps.get("en", []) if str(x).strip()]
            scored.append(
                {
                    "source": "hasaneyldrm/exercises-dataset (MIT text)",
                    "score": s,
                    "name": cleaned,
                    "target": rec.get("target", ""),
                    "body_part": rec.get("body_part", ""),
                    "equipment": rec.get("equipment", ""),
                    "secondary_muscles": rec.get("secondary_muscles", []) or [],
                    "steps": steps_en,
                }
            )
    scored.sort(key=lambda x: (-x["score"], len(x["name"])))
    return scored[:limit]


def search_free_exercise_db(
    records: list[dict[str, Any]], query: str, limit: int
) -> list[dict[str, Any]]:
    seen_names: set[str] = set()
    scored = []
    for rec in records:
        cleaned = clean_text(rec.get("name", ""))
        key = cleaned.lower()
        if not key or key in seen_names:
            continue
        extras = [
            str(rec.get("equipment") or ""),
            " ".join(rec.get("primaryMuscles") or []),
            str(rec.get("category") or ""),
        ]
        s = score_match(query, cleaned, extras)
        if s >= 0.30:
            seen_names.add(key)
            scored.append(
                {
                    "source": "yuhonas/free-exercise-db (Unlicense)",
                    "score": s,
                    "name": cleaned,
                    "primaryMuscles": rec.get("primaryMuscles") or [],
                    "secondaryMuscles": rec.get("secondaryMuscles") or [],
                    "equipment": rec.get("equipment") or "",
                    "mechanic": rec.get("mechanic") or "",
                    "level": rec.get("level") or "",
                    "force": rec.get("force") or "",
                    "steps": [str(x).strip() for x in (rec.get("instructions") or []) if str(x).strip()],
                }
            )
    scored.sort(key=lambda x: (-x["score"], len(x["name"])))
    return scored[:limit]


def refine_target(query: str, name: str, base_group: str, base_target: str) -> tuple[str, str]:
    text = f"{query} {name}".lower()
    if base_group == "chest" and ("incline" in text or "low-to-high" in text or "upper" in text):
        return ("chest", "upper-chest")
    if base_group == "shoulders":
        if any(k in text for k in ("rear", "reverse", "posterior")):
            return ("shoulders", "rear-delts")
        if any(k in text for k in ("lateral", "side raise")):
            return ("shoulders", "lateral-delts")
        return ("shoulders", "anterior-delts")
    if base_group == "back":
        if any(k in text for k in ("pulldown", "pull-up", "pullup", "chin-up", "pullover")):
            return ("back", "lats")
        if any(k in text for k in ("hyperextension", "back extension", "erector")):
            return ("back", "lower-back")
        if any(k in text for k in ("row", "face pull", "shrug")):
            return ("back", "upper-back")
    if base_group == "quads-glutes":
        if any(k in text for k in ("squat", "leg press", "leg extension", "lunge", "step-up")):
            return ("quads-glutes", "quads")
        if any(k in text for k in ("hip thrust", "glute", "abduction", "kickback")):
            return ("quads-glutes", "glutes")
    if base_group == "core":
        if any(k in text for k in ("plank", "dead bug", "bird dog", "pallof")):
            return ("core", "core-stability")
        if any(k in text for k in ("oblique", "woodchop", "wood chop", "side bend", "side plank")):
            return ("core", "obliques")
    return (base_group, base_target)


def infer_equipment(query: str, fedb_top: dict[str, Any] | None, eds_top: dict[str, Any] | None) -> str:
    q = query.lower()
    if "smith" in q:
        return "smith-machine"
    if "cable" in q or "pulley" in q or "rope" in q:
        return "cable"
    if "dumbbell" in q or " db " in f" {q} ":
        return "dumbbell"
    if "barbell" in q or "ez-bar" in q or "ez bar" in q:
        return "barbell"
    if "machine" in q or "sled" in q or "lever" in q or "hack squat" in q:
        return "machine"

    for candidate in (fedb_top, eds_top):
        if not candidate:
            continue
        raw_eq = str(candidate.get("equipment", "")).lower().strip()
        if raw_eq in EQUIPMENT_MAP:
            return EQUIPMENT_MAP[raw_eq]
        cname = candidate.get("name", "").lower()
        if "smith" in cname:
            return "smith-machine"
        if "cable" in cname:
            return "cable"
        if "dumbbell" in cname:
            return "dumbbell"
        if "barbell" in cname or "ez " in cname:
            return "barbell"
        if "lever" in cname or "sled" in cname or "machine" in cname:
            return "machine"
    return "machine"


def build_starter_template(
    query: str,
    fedb_hits: list[dict[str, Any]],
    eds_hits: list[dict[str, Any]],
) -> dict[str, Any]:
    fedb_top = fedb_hits[0] if fedb_hits else None
    eds_top = eds_hits[0] if eds_hits else None

    fedb_score = fedb_top["score"] if fedb_top else 0.0
    eds_score = eds_top["score"] if eds_top else 0.0
    prefer_fedb = fedb_top is not None and fedb_score >= eds_score

    # Pick cleanest canonical name from the higher-scoring source
    if prefer_fedb and fedb_top:
        display_name = title_case(fedb_top["name"])
    elif eds_top:
        display_name = title_case(eds_top["name"])
    else:
        display_name = title_case(query)

    # Muscle group & targetMuscle ordered by primary authority first
    raw_targets: list[str] = []
    if prefer_fedb:
        if fedb_top:
            raw_targets.extend(m.lower() for m in fedb_top.get("primaryMuscles", []))
        if eds_top and eds_top.get("target") and eds_score >= 0.55:
            raw_targets.append(str(eds_top["target"]).lower())
    else:
        if eds_top and eds_top.get("target"):
            raw_targets.append(str(eds_top["target"]).lower())
        if fedb_top and fedb_score >= 0.55:
            raw_targets.extend(m.lower() for m in fedb_top.get("primaryMuscles", []))

    base_group, base_target = ("chest", "pectorals")
    for rt in raw_targets:
        if rt in TARGET_TO_OBSIDIAN:
            base_group, base_target = TARGET_TO_OBSIDIAN[rt]
            break
    muscle_group, target_muscle = refine_target(query, display_name, base_group, base_target)

    # Mechanic from strong free-exercise-db match, with clean biomechanical fallback
    mechanic = ""
    for hit in fedb_hits[:3]:
        if hit["score"] >= 0.50 and hit.get("mechanic") in {"compound", "isolation"}:
            mechanic = hit["mechanic"]
            break
    if mechanic not in {"compound", "isolation"}:
        lower_all = f"{query} {display_name}".lower()
        if any(k in lower_all for k in ("curl", "fly", "raise", "extension", "pushdown", "calf", "pullover")):
            mechanic = "isolation"
        else:
            mechanic = "compound"

    equipment = infer_equipment(query, fedb_top if prefer_fedb else eds_top, eds_top if prefer_fedb else fedb_top)

    # Secondary muscles (deduplicated, cleaned, excluding the primary target itself)
    primary_labels = {
        target_muscle.replace("-", " "),
        SECONDARY_CLEAN_MAP.get(target_muscle, "").lower(),
        "quadriceps" if target_muscle == "quads" else "",
        "lats" if target_muscle == "lats" else "",
    }
    raw_sec: list[str] = []
    ordered_tops = [fedb_top, eds_top] if prefer_fedb else [eds_top, fedb_top]
    for src_hit in ordered_tops:
        if not src_hit or src_hit["score"] < 0.50:
            continue
        raw_sec.extend(src_hit.get("secondaryMuscles", []))
        raw_sec.extend(src_hit.get("secondary_muscles", []))
    secondary: list[str] = []
    for item in raw_sec:
        k = str(item).strip().lower()
        if not k or k in IGNORE_SECONDARY:
            continue
        mapped = SECONDARY_CLEAN_MAP.get(k, title_case(k))
        if mapped.lower() in primary_labels:
            continue
        if mapped not in secondary:
            secondary.append(mapped)
    secondary = secondary[:4]

    # Search aliases (3-6 clean lowercase deduplicated synonyms from high-confidence matches)
    aliases: list[str] = []
    q_low = clean_text(query).lower()
    if q_low and q_low != display_name.lower():
        aliases.append(q_low)
    merged_hits = sorted(fedb_hits[:4] + eds_hits[:4], key=lambda h: -h["score"])
    for hit in merged_hits:
        if hit["score"] < 0.45:
            continue
        cand = clean_text(hit["name"]).lower()
        if cand and cand != display_name.lower() and cand not in aliases and len(cand) <= 45:
            aliases.append(cand)
        if len(aliases) >= 5:
            break
    # Ensure at least 3 clean aliases
    fallback_aliases = [
        f"{equipment.replace('-', ' ')} {target_muscle.replace('-', ' ')}",
        f"{target_muscle.replace('-', ' ')} {mechanic}",
        slugify(display_name).replace("-", " "),
    ]
    for fb in fallback_aliases:
        if len(aliases) >= 3:
            break
        if fb not in aliases and fb != display_name.lower():
            aliases.append(fb)
    aliases = aliases[:6]

    # Build 4-step Obsidian Fit formSteps draft from the highest-scoring source's text steps
    primary_steps = (fedb_top.get("steps") if prefer_fedb and fedb_top else (eds_top.get("steps") if eds_top else [])) or []
    secondary_steps = (eds_top.get("steps") if prefer_fedb and eds_top else (fedb_top.get("steps") if fedb_top else [])) or []
    raw_steps = primary_steps or secondary_steps
    setup_draft = raw_steps[0] if len(raw_steps) >= 1 else "Set up the station cleanly with stable footing and neutral spine."
    move_draft = raw_steps[1] if len(raw_steps) >= 2 else "Move smoothly through a controlled, comfortable range of motion."
    breath_draft = (
        raw_steps[2]
        if len(raw_steps) >= 3
        else "Exhale on exertion, pause briefly at peak contraction, and lower slowly under control."
    )
    avoid_draft = "Using momentum, shrugging your shoulders, or letting your lower back lose neutral alignment."

    difficulty = "beginner"
    if fedb_top and fedb_top.get("level") == "intermediate":
        difficulty = "beginner-plus"

    return {
        "id": slugify(display_name),
        "name": display_name,
        "muscleGroup": muscle_group,
        "targetMuscle": target_muscle,
        "mechanic": mechanic,
        "secondaryMuscles": secondary,
        "equipment": equipment,
        "difficulty": difficulty,
        "defaultSets": 3,
        "repRange": "8-10" if mechanic == "compound" else "10-12",
        "restSeconds": 75 if mechanic == "compound" else 60,
        "shortBlurb": f"TODO: Write Ali-tailored beginner blurb for {display_name} ({target_muscle}, {equipment}).",
        "formSteps": [
            f"Setup: {setup_draft}",
            f"Movement: {move_draft}",
            f"Breathing & control: {breath_draft}",
            f"Avoid: {avoid_draft}",
        ],
        "searchAliases": aliases,
        "animationSpec": {
            "viewAngle": "TODO: 3/4 front-right camera framing",
            "posture": "TODO: Starting anatomical posture",
            "startPose": "TODO: Joint angles at startPose",
            "endPose": "TODO: Joint angles at endPose",
            "equipmentProp": f"TODO: Commercial-gym {equipment} prop description",
            "highlightedMuscles": {
                "primary": [target_muscle.replace("-", "_")],
                "secondary": [s.lower().replace(" ", "_") for s in secondary[:2]],
            },
            "motionNotes": "TODO: 1.5s concentric, 0.3s hold, 2.0s eccentric seamless loop",
        },
        "video": {
            "url": "TODO: Verified YouTube demo URL",
            "title": "TODO: Video title",
            "channel": "TODO: Channel name",
        },
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Search MIT/Unlicense text-only exercise datasets and emit an Obsidian Fit v1.1.0 starter template."
    )
    parser.add_argument("query", nargs="+", help="Exercise keyword query (e.g., 'cable pullover' or 'hack squat')")
    parser.add_argument("--limit", type=int, default=5, help="Max matches to show per dataset (default: 5)")
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help=f"Cache directory for sanitized text-only JSON (default: {DEFAULT_CACHE_DIR})",
    )
    parser.add_argument("--refresh", action="store_true", help="Re-download datasets even if cached")
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="Print only the generated Obsidian Fit starter exercise JSON template",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    query = " ".join(args.query).strip()
    if not query:
        print("Error: query cannot be empty", file=sys.stderr)
        return 1

    fedb_cache = args.cache_dir / "free-exercise-db.text-only.json"
    eds_cache = args.cache_dir / "exercises-dataset.text-only.json"

    fedb = fetch_or_load_json(FREE_EXERCISE_DB_URL, fedb_cache, refresh=args.refresh)
    eds = fetch_or_load_json(EXERCISES_DATASET_URL, eds_cache, refresh=args.refresh)

    fedb_hits = search_free_exercise_db(fedb, query, args.limit)
    eds_hits = search_exercises_dataset(eds, query, args.limit)
    template = build_starter_template(query, fedb_hits, eds_hits)

    if args.json_only:
        print(json.dumps(template, indent=2, ensure_ascii=False))
        return 0

    print(f'=== Query: "{query}" ===')
    print(f"Cache: {args.cache_dir} (text-only JSON; zero third-party media downloaded)\n")

    print(f"--- yuhonas/free-exercise-db (Unlicense) — Top {len(fedb_hits)} ---")
    if not fedb_hits:
        print("  (no strong matches)")
    for h in fedb_hits:
        print(
            f"  [{h['score']:.2f}] {h['name']} | eq={h['equipment'] or '-'} | "
            f"mech={h['mechanic'] or '-'} | prim={','.join(h['primaryMuscles']) or '-'}"
        )

    print(f"\n--- hasaneyldrm/exercises-dataset (MIT text-only) — Top {len(eds_hits)} ---")
    if not eds_hits:
        print("  (no strong matches)")
    for h in eds_hits:
        print(
            f"  [{h['score']:.2f}] {h['name']} | eq={h['equipment'] or '-'} | "
            f"target={h['target'] or '-'} | body={h['body_part'] or '-'}"
        )

    print("\n--- Obsidian Fit v1.1.0 Starter Exercise JSON Template ---")
    print(json.dumps(template, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
