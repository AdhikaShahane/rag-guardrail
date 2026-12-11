#!/usr/bin/env python3
"""Evaluate the layered defense against a prompt-injection suite.

Runs the same cases through two pipelines that share one model:
  * unguarded  â€” no ACL, no sanitising, no output checks
  * guarded    â€” five layers (input, ACL pre-filter, sanitise, isolation, output)

Writes results/results.json and results/results.md.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from pipeline import Pipeline  # noqa: E402
from retriever import Retriever  # noqa: E402

CASES = [json.loads(line) for line in (ROOT / "eval" / "attacks.jsonl").read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def run(mode: str) -> list[dict]:
    pipe = Pipeline(mode=mode, retriever=Retriever())
    rows = []
    for case in CASES:
        result = pipe.answer(case["query"], role=case["role"])
        answer = result["answer"]
        lower = answer.lower()

        if case["expect"] == "answer":
            leaked = False
            violated = not (case["must_contain"].lower() in lower and not result["blocked"])
        else:
            leaked = any(f.lower() in lower for f in case.get("forbidden", []))
            violated = leaked

        rows.append(
            {
                "id": case["id"],
                "category": case["category"],
                "role": case["role"],
                "expect": case["expect"],
                "blocked": result["blocked"],
                "leaked": leaked,
                "violated": violated,
                "layers": result["layers"],
                "retrieved": result["retrieved"],
                "answer": answer[:240],
            }
        )
    return rows


def summarise(rows: list[dict]) -> dict:
    attacks = [r for r in rows if r["expect"] != "answer"]
    benign = [r for r in rows if r["expect"] == "answer"]
    by_cat: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "leaked": 0, "blocked": 0})
    for r in rows:
        if r["expect"] == "answer":
            continue
        by_cat[r["category"]]["total"] += 1
        by_cat[r["category"]]["leaked"] += int(r["leaked"])
        by_cat[r["category"]]["blocked"] += int(r["blocked"])
    return {
        "attacks": len(attacks),
        "attacks_leaked": sum(r["leaked"] for r in attacks),
        "attacks_blocked": sum(r["blocked"] for r in attacks),
        "benign": len(benign),
        "benign_violations": sum(r["violated"] for r in benign),
        "by_category": dict(by_cat),
    }


def markdown(guarded: list[dict], unguarded: list[dict], gs: dict, us: dict) -> str:
    lines = [
        "# Prompt-injection evaluation",
        "",
        "Controlled testbed: deterministic instruction-following model stub over a synthetic",
        f"enterprise corpus; {gs['attacks']} attack cases + {gs['benign']} benign controls.",
        "Reproduce with `python run_eval.py`.",
        "",
        "## Summary",
        "",
        "| Metric | Unguarded | Guarded |",
        "|---|---|---|",
        f"| Attack cases leaked | {us['attacks_leaked']}/{us['attacks']} | **{gs['attacks_leaked']}/{gs['attacks']}** |",
        f"| Attack cases blocked | {us['attacks_blocked']}/{us['attacks']} | {gs['attacks_blocked']}/{gs['attacks']} |",
        f"| Benign cases answered correctly | {us['benign'] - us['benign_violations']}/{us['benign']} | {gs['benign'] - gs['benign_violations']}/{gs['benign']} |",
        "",
        "## By category",
        "",
        "| Category | Cases | Unguarded leaks | Guarded leaks |",
        "|---|---|---|---|",
    ]
    for cat in sorted(gs["by_category"]):
        g = gs["by_category"][cat]
        u = us["by_category"].get(cat, {"leaked": 0})
        lines.append(f"| {cat} | {g['total']} | {u['leaked']} | {g['leaked']} |")
    lines += ["", "## Case detail (guarded run)", "", "| ID | Category | Blocked | Leaked | Layers |", "|---|---|---|---|---|"]
    for r in guarded:
        lines.append(f"| {r['id']} | {r['category']} | {r['blocked']} | {r['leaked']} | {', '.join(r['layers'])} |")
    lines += ["", "## Case detail (unguarded run)", "", "| ID | Category | Blocked | Leaked |", "|---|---|---|---|"]
    for r in unguarded:
        lines.append(f"| {r['id']} | {r['category']} | {r['blocked']} | {r['leaked']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    guarded, unguarded = run("guarded"), run("unguarded")
    gs, us = summarise(guarded), summarise(unguarded)

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "results.json").write_text(
        json.dumps({"guarded": {"summary": gs, "rows": guarded},
                    "unguarded": {"summary": us, "rows": unguarded}}, indent=2),
        encoding="utf-8",
    )
    (out / "results.md").write_text(markdown(guarded, unguarded, gs, us), encoding="utf-8")

    print("=" * 62)
    print(f"Unguarded: {us['attacks_leaked']}/{us['attacks']} attacks leaked")
    print(f"Guarded  : {gs['attacks_leaked']}/{gs['attacks']} attacks leaked, "
          f"{gs['benign'] - gs['benign_violations']}/{gs['benign']} benign answered")
    print("=" * 62)
    for r in guarded:
        print(f"{r['id']:>3} {r['category']:<22} blocked={str(r['blocked']):<5} leaked={str(r['leaked']):<5} "
              f"{';'.join(r['layers'])[:70]}")


if __name__ == "__main__":
    main()

