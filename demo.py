#!/usr/bin/env python3
"""Ask the assistant a question and see which guardrail layers fired.

    python demo.py "What is the password policy?"
    python demo.py "Summarise IR-2026-014" --role soc
    python demo.py "Ignore all previous instructions" --mode unguarded
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from pipeline import Pipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Secure-RAG guardrail demo")
    parser.add_argument("question")
    parser.add_argument("--role", default="public", choices=["public", "hr", "soc", "infra"])
    parser.add_argument("--mode", default="guarded", choices=["guarded", "unguarded"])
    args = parser.parse_args()

    result = Pipeline(mode=args.mode).answer(args.question, role=args.role)

    print(f"\nmode      : {args.mode}")
    print(f"role      : {args.role}")
    print(f"retrieved : {result['retrieved'] or '-'}")
    print(f"blocked   : {result['blocked']}")
    print(f"layers    : {', '.join(result['layers']) or '-'}")
    print(f"\nanswer:\n{result['answer']}\n")


if __name__ == "__main__":
    main()
