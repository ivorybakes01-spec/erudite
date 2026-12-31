#!/usr/bin/env python3
"""Run the real ACE/ERG translator acceptance corpus and preserve parser evidence.

Run from the repository root with the Erudite virtual environment active:
    python scripts/translation_acceptance.py
    python scripts/translation_acceptance.py --output /tmp/eru-acceptance.json

Each case records the full debug result, including raw MRS and DMRS for up to
--top parse candidates. NEEDS_REVIEW is a normal translator result, not a
harness failure. Exceptions are recorded and the remaining cases continue.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
import sys
from typing import Any

# Running a file under scripts/ places that directory, not necessarily the
# repository root, at sys.path[0]. Add the root so the local package is used.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from eru.translation.english_to_cbit import translate_sentence

CASES: tuple[tuple[str, str], ...] = (
    # B — basic sentence structures
    ("B01", "The dog chased the cat."),
    ("B02", "Zor opened the door."),
    ("B03", "The red door opened."),
    ("B04", "The bird sings."),
    ("B05", "The boy kicked the ball."),
    ("B06", "The woman gave the child a book."),
    ("B07", "The man sent a letter to the woman."),
    ("B08", "The cat slept on the chair."),
    ("B09", "The children built a house."),
    ("B10", "The machine stopped."),
    # P — properties and descriptions
    ("P01", "The red door opened."),
    ("P02", "The small dog chased the cat."),
    ("P03", "The wooden table broke."),
    ("P04", "The tall building collapsed."),
    ("P05", "The blue car stopped."),
    ("P06", "The dog is large."),
    ("P07", "The flower is beautiful."),
    ("P08", "The metal door is heavy."),
    ("P09", "The old machine is broken."),
    ("P10", "The bright light disappeared."),
    # Q — determiners, quantity and number
    ("Q01", "A dog chased a cat."),
    ("Q02", "The dog chased the cat."),
    ("Q03", "Dogs chase cats."),
    ("Q04", "The dogs chased the cats."),
    ("Q05", "Every dog chased a cat."),
    ("Q06", "Some birds flew away."),
    ("Q07", "No child opened the door."),
    ("Q08", "Three people entered the room."),
    ("Q09", "Many stars appeared."),
    ("Q10", "A few children played outside."),
    # N — negation and polarity
    ("N01", "The dog did not chase the cat."),
    ("N02", "The door did not open."),
    ("N03", "The bird is not singing."),
    ("N04", "The machine never stopped."),
    ("N05", "Nobody entered the room."),
    ("N06", "Nothing moved."),
    ("N07", "The boy cannot swim."),
    ("N08", "The woman did not give the child a book."),
    ("N09", "The cat was not sleeping."),
    ("N10", "The lights are no longer on."),
    # R — relationships between events
    ("R01", "The dog chased the cat because the cat ran."),
    ("R02", "The boy fell because the floor was wet."),
    ("R03", "The woman opened the door and entered the room."),
    ("R04", "The child laughed after the dog barked."),
    ("R05", "The bird flew away before the storm began."),
    ("R06", "The man opened the box while the woman watched."),
    ("R07", "The machine stopped when the power failed."),
    ("R08", "The cat slept while the dog played."),
    ("R09", "The boy ran and then jumped."),
    ("R10", "The woman smiled because the child laughed."),
    # PR — pronouns and reference
    ("PR01", "I opened the door."),
    ("PR02", "You opened the door."),
    ("PR03", "He opened the door."),
    ("PR04", "She opened the door."),
    ("PR05", "They opened the door."),
    ("PR06", "The dog chased the cat because it ran."),
    ("PR07", "John saw Mary and he waved."),
    ("PR08", "The woman gave him the book."),
    ("PR09", "The boy picked up the ball and threw it."),
    ("PR10", "They told us that they were leaving."),
    # QN — questions
    ("QN01", "Did the dog chase the cat?"),
    ("QN02", "Is the door open?"),
    ("QN03", "Who opened the door?"),
    ("QN04", "What did the boy kick?"),
    ("QN05", "Where is the cat?"),
    ("QN06", "When did the machine stop?"),
    ("QN07", "Why did the bird fly away?"),
    ("QN08", "How is John doing?"),
    ("QN09", "Which door did the woman open?"),
    ("QN10", "How many children entered the room?"),
    # S — commands, requests and speech acts
    ("S01", "Open the door."),
    ("S02", "Close the window."),
    ("S03", "Give me the book."),
    ("S04", "Please move the chair."),
    ("S05", "Do not open the box."),
    ("S06", "Tell the woman the truth."),
    ("S07", "Let the child enter."),
    ("S08", "Stop the machine."),
    ("S09", "Can you open the door?"),
    ("S10", "The man said that the door was open."),
    # M — modality and uncertainty
    ("M01", "The dog might chase the cat."),
    ("M02", "The door must be open."),
    ("M03", "The woman can swim."),
    ("M04", "The boy should study."),
    ("M05", "The machine may stop."),
    ("M06", "The bird will probably fly away."),
    ("M07", "The child wants to leave."),
    ("M08", "The man tried to open the door."),
    ("M09", "The woman believes that the door is open."),
    ("M10", "The dog could have chased the cat."),
    # T — time and location
    ("T01", "The dog chased the cat yesterday."),
    ("T02", "The woman will open the door tomorrow."),
    ("T03", "The child is playing now."),
    ("T04", "The bird flew away in the morning."),
    ("T05", "The man waited for an hour."),
    ("T06", "The cat slept under the table."),
    ("T07", "The boy ran into the room."),
    ("T08", "The woman walked from the house to the shop."),
    ("T09", "The machine stopped at midnight."),
    ("T10", "The children are playing outside."),
    # C — complex constructions
    ("C01", "The dog that chased the cat ran away."),
    ("C02", "The woman who opened the door entered the room."),
    ("C03", "The boy said that the machine had stopped."),
    ("C04", "The man gave the book that he had bought to the child."),
    ("C05", "The cat slept because it was tired."),
    ("C06", "Although the door was open, the woman did not enter."),
    ("C07", "If the dog runs, the cat will hide."),
    ("C08", "The boy wanted the woman to open the door."),
    ("C09", "The fact that the machine stopped surprised the man."),
    ("C10", "The woman asked whether the child had arrived."),
    # A — ambiguity and semantic traps
    ("A01", "The man saw the woman with the telescope."),
    ("A02", "The old men and women entered the room."),
    ("A03", "The dog chased the cat with the red collar."),
    ("A04", "The chicken is ready to eat."),
    ("A05", "The boy watched the girl with binoculars."),
    ("A06", "The woman told the man that she was leaving."),
    ("A07", "Visiting relatives can be annoying."),
    ("A08", "The man saw the dog near the bank."),
    ("A09", "The child did not say that the door was open."),
    ("A10", "The dog chased the cat, and the cat chased the mouse."),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grammar", default=None, help="Compiled ERG grammar path.")
    parser.add_argument("--ace", default=None, help="ACE executable path.")
    parser.add_argument("--top", type=int, default=5, help="Parse candidates to preserve (default: 5).")
    parser.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        help="Run only this case ID; may be supplied more than once (for example --case N01 --case A08).",
    )
    parser.add_argument(
        "--output",
        default="/tmp/eru-translation-acceptance.json",
        help="JSON evidence output path (default: /tmp/eru-translation-acceptance.json).",
    )
    args = parser.parse_args()
    if args.top < 1:
        parser.error("--top must be at least 1")

    selected_cases = CASES
    if args.case_ids:
        requested = set(args.case_ids)
        known = {case_id for case_id, _sentence in CASES}
        unknown = requested - known
        if unknown:
            parser.error("unknown case ID(s): " + ", ".join(sorted(unknown)))
        selected_cases = tuple(
            (case_id, sentence) for case_id, sentence in CASES
            if case_id in requested
        )

    results: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for case_id, sentence in selected_cases:
        kwargs: dict[str, Any] = {"include_debug": True, "top": args.top}
        if args.grammar:
            kwargs["grammar"] = args.grammar
        if args.ace:
            kwargs["ace_executable"] = args.ace
        try:
            result = translate_sentence(sentence, **kwargs)
            status = str(result.get("translation_status", "UNKNOWN"))
            counts[status] += 1
            results.append({"case_id": case_id, **result})
            detail = ""
            if status == "NEEDS_REVIEW":
                warnings = result.get("warnings") or []
                detail = f" — {warnings[0]}" if warnings else ""
            print(f"{case_id}: {status}{detail}")
        except Exception as exc:  # keep the corpus running after an individual failure
            counts["HARNESS_ERROR"] += 1
            results.append({
                "case_id": case_id,
                "input": sentence,
                "translation_status": "HARNESS_ERROR",
                "error_type": type(exc).__name__,
                "error": str(exc),
            })
            print(f"{case_id}: HARNESS_ERROR — {type(exc).__name__}: {exc}")

    payload = {
        "corpus": "ERUDITE translator acceptance corpus",
        "case_count": len(selected_cases),
        "counts": dict(sorted(counts.items())),
        "results": results,
    }
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print("\nSUMMARY")
    for status, count in sorted(counts.items()):
        print(f"{status}: {count}")
    print(f"Evidence JSON: {output}")
    return 1 if counts["HARNESS_ERROR"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
