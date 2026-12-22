import argparse
import json
from pathlib import Path
from .checker import load_corpus, load_jsonl, evaluate, ValidationError


def main():
    p = argparse.ArgumentParser(description="Evaluate sufficient mathematical conditions (development demo).")
    p.add_argument("--data", type=Path, default=Path("archive/data"))
    p.add_argument("--query", help="Optional query ID, e.g. Q04")
    p.add_argument("--out", type=Path, help="Optional JSON output file")
    args = p.parse_args()
    try:
        statements = load_corpus(args.data)
        queries = load_jsonl(args.data / "queries.jsonl", "query_id")
        if args.query:
            queries = [q for q in queries if q["query_id"] == args.query]
            if not queries:
                raise ValidationError("query ID not found")
        results = [evaluate(statements, q) for q in queries]
        output = json.dumps(results, indent=2, sort_keys=True) + "\n"
        if args.out:
            args.out.write_text(output, encoding="utf-8")
        else:
            print(output, end="")
    except (ValidationError, OSError, KeyError, TypeError) as e:
        p.exit(2, f"error: {e}\n")

if __name__ == "__main__":
    main()
