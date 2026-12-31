#!/usr/bin/env python3

import argparse
import json


def sort_key(value, case_insensitive=True):
    """Generate an alphabetical sorting key."""

    if isinstance(value, dict):
        value = value.get("name", json.dumps(value, sort_keys=True))

    if value is None:
        value = ""

    if not isinstance(value, str):
        value = str(value)

    return value.casefold() if case_insensitive else value


def recursive_sort(obj, case_insensitive=True):
    """Recursively sort dictionaries and lists."""

    if isinstance(obj, dict):
        return {
            key: recursive_sort(value, case_insensitive)
            for key, value in sorted(
                obj.items(),
                key=lambda item: sort_key(item[0], case_insensitive)
            )
        }

    if isinstance(obj, list):
        return sorted(
            (recursive_sort(item, case_insensitive) for item in obj),
            key=lambda item: sort_key(item, case_insensitive)
        )

    return obj


def main():
    parser = argparse.ArgumentParser(
        description="Recursively sort JSON dictionaries and lists."
    )

    parser.add_argument("input", help="Input JSON file")
    parser.add_argument("output", help="Output JSON file")

    parser.add_argument(
        "--indent", type=int, default=4,
        help="Number of indentation spaces (default: 4)"
    )

    parser.add_argument(
        "--case-sensitive", action="store_true", default=True,
        help="Use case-sensitive alphabetical sorting"
    )

    parser.add_argument(
        "--ascii", action="store_true", default=True,
        help="True = Ignore Unicode characters"
    )

    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)

    data = recursive_sort(
        data,
        case_insensitive=not args.case_sensitive
    )

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            indent=args.indent,
            ensure_ascii=args.ascii
        )
        f.write("\n")


if __name__ == "__main__":
    main()

