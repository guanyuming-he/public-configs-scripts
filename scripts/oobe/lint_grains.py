#!/usr/bin/env python3
"""Statically compare Salt grain usage with OOBE grain definitions.

This tool is deliberately read-only. It does not evaluate Jinja, execute Salt,
modify JSON, or attempt to decide which Salt grains should be exposed in OOBE.
Run from any working directory:

    python scripts/oobe/lint_grains.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_SALT_ROOT = REPO_ROOT / "srv" / "salt"
DEFAULT_GRAINS_DIR = HERE / "config" / "grains"

# Salt's built-in grains are not user-defined inputs for this configurator.
BUILTIN_GRAINS = {
    "os", "os_family", "osfullname", "osrelease", "osrelease_info",
    "oscodename", "osarch", "kernel", "kernelrelease", "kernelversion",
    "cpuarch", "num_cpus", "num_gpus", "mem_total", "host", "fqdn",
    "domain", "localhost", "id", "nodename", "manufacturer", "productname",
    "serialnumber", "biosversion", "biosreleasedate", "pythonversion",
}

# Grain access patterns. This is intentionally a small static recognizer, not
# a Jinja parser. Unknown/dynamic expressions are reported as such.
GRAIN_GET = re.compile(
    r"\bgrains\s*\.\s*get\s*\(\s*(['\"])([a-z][a-z0-9_]*)\1"
)
GRAIN_INDEX = re.compile(
    r"\bgrains\s*\[\s*(['\"])([a-z][a-z0-9_]*)\1\s*\]"
)
GRAIN_ATTRIBUTE = re.compile(r"\bgrains\s*\.\s*([a-z][a-z0-9_]*)\b")
DYNAMIC_GET = re.compile(r"\bgrains\s*\.\s*get\s*\(\s*([a-z_]\w*)\s*[,) ]")
LOOP_LITERAL_LIST = re.compile(
    r"\bfor\s+([a-z_]\w*)\s+in\s*\[([^\]]*)\]", re.S
)
STRING_LITERAL = re.compile(r"(['\"])([a-z][a-z0-9_]*)\1")
JINJA_COMMENT = re.compile(r"\{#.*?#\}", re.S)


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    message: str
    details: tuple[str, ...] = ()


@dataclass
class SaltScan:
    references: dict[str, set[str]]
    unresolved_dynamic: set[str]
    category_names: list[str]
    toolchain_names: list[str]
    editor_names: list[str]


def _without_comments(source: str) -> str:
    """Remove Jinja comments and full-line YAML/SLS comments."""
    source = JINJA_COMMENT.sub("", source)
    return "\n".join(
        line for line in source.splitlines()
        if not line.lstrip().startswith("#")
    )


def _dict_keys(source: str, variable: str) -> list[tuple[str, str]]:
    """Extract top-level quoted keys from a simple `{% set x = {...} %}`."""
    start = re.search(
        rf"\{{%\s*set\s+{re.escape(variable)}\s*=\s*\{{", source
    )
    if not start:
        return []

    # Find the matching outer brace while ignoring braces inside quoted strings
    # and comments. The declaration is data-like Jinja, not arbitrary code.
    i = start.end() - 1
    depth = 0
    quote = None
    escaped = False
    end = None
    while i < len(source):
        char = source[i]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
        i += 1
    if end is None:
        return []

    body = source[start.end():end]
    keys: list[tuple[str, str]] = []
    depth = 1
    i = 0
    while i < len(body):
        char = body[i]
        if char in "'\"":
            quote = char
            j = i + 1
            escaped = False
            while j < len(body):
                current = body[j]
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    break
                j += 1
            if j >= len(body):
                break
            if depth == 1:
                k = j + 1
                while k < len(body) and body[k].isspace():
                    k += 1
                if k < len(body) and body[k] == ":":
                    value = body[i + 1:j]
                    if re.fullmatch(r"[a-z][a-z0-9_+.-]*", value):
                        keys.append((quote, value))
            i = j + 1
            continue
        if char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
        i += 1
    return keys


def _keys_as_strings(source: str, variable: str) -> list[str]:
    return [match[1] for match in _dict_keys(source, variable)]


def scan_salt(salt_root: Path) -> SaltScan:
    references: dict[str, set[str]] = defaultdict(set)
    unresolved_dynamic: set[str] = set()
    all_text: dict[Path, str] = {}

    for path in sorted(salt_root.rglob("*")):
        if not path.is_file() or "files" in path.relative_to(salt_root).parts:
            continue
        if path.suffix not in {".sls", ".jinja", ".j2"}:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise RuntimeError(f"cannot read {path}: {exc}") from exc
        source = _without_comments(raw)
        all_text[path] = source
        relative = path.relative_to(salt_root).as_posix()

        def location(offset: int) -> str:
            line = source.count("\n", 0, offset) + 1
            return f"{relative}:{line}"

        for pattern in (GRAIN_GET, GRAIN_INDEX):
            for match in pattern.finditer(source):
                references[match.group(2)].add(location(match.start()))
        for match in GRAIN_ATTRIBUTE.finditer(source):
            name = match.group(1)
            if name not in {"get", "items", "keys", "values"}:
                references[name].add(location(match.start()))

        # Resolve common dynamic access such as:
        #   for key in ['devel', ...]: grains.get(key)
        dynamic_vars = set(DYNAMIC_GET.findall(source))
        for variable in dynamic_vars:
            resolved = False
            for loop in LOOP_LITERAL_LIST.finditer(source):
                if loop.group(1) == variable:
                    values = [value for _, value in STRING_LITERAL.findall(loop.group(2))]
                    for value in values:
                        references[value].add(location(loop.start()))
                    resolved = True
            if not resolved:
                for access in re.finditer(rf"\bgrains\s*\.\s*get\s*\(\s*{re.escape(variable)}\b", source):
                    unresolved_dynamic.add(f"{location(access.start())}: grains.get({variable})")

    # The central maps contain the data-like declarations from which a few
    # grain choice sets can be inferred with reasonable confidence.
    root_map = next(
        (text for path, text in all_text.items()
         if path.name == "map.jinja" and path.parent == salt_root),
        "",
    )
    devel_map = next(
        (text for path, text in all_text.items()
         if path.as_posix().endswith("/devel/map.jinja")),
        "",
    )

    category_names = _keys_as_strings(root_map, "categories")
    toolchain_names = _keys_as_strings(root_map, "toolchain_defs")
    editor_names = _keys_as_strings(devel_map, "editor_cmds")

    return SaltScan(
        references=dict(references),
        unresolved_dynamic=unresolved_dynamic,
        category_names=category_names,
        toolchain_names=toolchain_names,
        editor_names=editor_names,
    )


def infer_choices(scan: SaltScan) -> tuple[dict[str, set[str]], set[str]]:
    """Return only choice sets supported by clear naming/data conventions.

    `devel` and `devel_categories` deliberately remain unverified: the Salt
    model mixes role states, package categories, and special-case roles, so
    their semantics cannot safely be recovered from names alone.
    """
    categories = scan.category_names
    choices: dict[str, set[str]] = {}

    desktop = {
        match.group(1)
        for name in categories
        if (match := re.fullmatch(r"(xfce|kde)_(?:minimal|standard|full)", name))
    }
    desktop_flavor = {
        match.group(1)
        for name in categories
        if (match := re.fullmatch(r"(?:xfce|kde)_(minimal|standard|full)", name))
    }
    if desktop:
        choices["desktop"] = desktop
    if desktop_flavor:
        choices["desktop_flavor"] = desktop_flavor

    desktop_apps = {
        name.removeprefix("desktop_")
        for name in categories
        if name.startswith("desktop_") and name != "desktop_basic"
    }
    if desktop_apps:
        choices["desktop_apps"] = desktop_apps

    utility = {
        name.removeprefix("utility_")
        for name in categories if name.startswith("utility_")
    }
    if utility:
        choices["utility"] = utility

    editors = {name.removeprefix("edit_") for name in categories if name.startswith("edit_")}
    if scan.editor_names:
        editors.update(scan.editor_names)
    if editors:
        choices["editor"] = editors

    if scan.toolchain_names:
        choices["toolchain"] = set(scan.toolchain_names)

    return choices, {"devel", "devel_categories"}


def _condition_grains(value) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        if isinstance(value.get("grain"), str):
            found.add(value["grain"])
        for child in value.values():
            found.update(_condition_grains(child))
    elif isinstance(value, list):
        for child in value:
            found.update(_condition_grains(child))
    return found


def load_oobe_definitions(grains_dir: Path) -> tuple[dict[str, dict], dict[str, Path], list[Finding]]:
    definitions: dict[str, dict] = {}
    locations: dict[str, Path] = {}
    findings: list[Finding] = []

    files = sorted(grains_dir.glob("*.json"))
    if not files:
        raise RuntimeError(f"no grain JSON files found in {grains_dir}")

    for path in files:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(Finding("ERROR", "JSON001", f"{path.name}: cannot load JSON: {exc}"))
            continue
        if not isinstance(document, dict) or not isinstance(document.get("grains"), list):
            findings.append(Finding("ERROR", "JSON002", f"{path.name}: expected an object with a 'grains' array"))
            continue

        for item in document["grains"]:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                findings.append(Finding("ERROR", "JSON003", f"{path.name}: malformed grain definition (missing string 'name')"))
                continue
            name = item["name"]
            if name in definitions:
                findings.append(Finding(
                    "ERROR", "JSON004", f"grain {name!r} is defined more than once",
                    (locations[name].name, path.name),
                ))
                continue
            definitions[name] = item
            locations[name] = path

    return definitions, locations, findings


def lint(salt_root: Path, grains_dir: Path) -> list[Finding]:
    scan = scan_salt(salt_root)
    definitions, locations, findings = load_oobe_definitions(grains_dir)
    salt_names = set(scan.references) - BUILTIN_GRAINS
    oobe_names = set(definitions)

    for name in sorted(salt_names - oobe_names):
        findings.append(Finding(
            "WARNING", "GRAIN001", f"Salt references grain {name!r}, but OOBE has no definition",
            tuple(sorted(scan.references[name])),
        ))
    for name in sorted(oobe_names - salt_names):
        findings.append(Finding(
            "WARNING", "GRAIN002", f"OOBE defines grain {name!r}, but no Salt reference was found",
            (locations[name].name,),
        ))

    for name, definition in definitions.items():
        for condition_name in sorted(_condition_grains(definition.get("when"))):
            if condition_name not in oobe_names:
                findings.append(Finding(
                    "ERROR", "GRAIN003",
                    f"grain {name!r} has a condition referencing undefined OOBE grain {condition_name!r}",
                    (locations[name].name,),
                ))

    expected_choices, unchecked_choices = infer_choices(scan)
    for name, expected in sorted(expected_choices.items()):
        definition = definitions.get(name)
        if definition is None:
            continue
        actual = {
            item.get("value") if isinstance(item, dict) else item
            for item in definition.get("choices", [])
        }
        missing = expected - actual
        stale = actual - expected
        if missing:
            findings.append(Finding(
                "WARNING", "CHOICE001", f"{name!r} is missing Salt-derived choices",
                tuple(sorted(missing)),
            ))
        if stale:
            findings.append(Finding(
                "WARNING", "CHOICE002", f"{name!r} has choices not found in the recognized Salt declarations",
                tuple(sorted(stale)),
            ))

    for name in sorted(unchecked_choices & oobe_names):
        findings.append(Finding(
            "INFO", "CHOICE003",
            f"choice consistency for {name!r} was not checked: Salt uses mixed role/category semantics",
            (locations[name].name,),
        ))

    for access in sorted(scan.unresolved_dynamic):
        findings.append(Finding(
            "INFO", "SALT001", "could not resolve dynamic grain access", (access,),
        ))

    return sorted(findings, key=lambda item: (item.severity, item.code, item.message))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salt-root", type=Path, default=DEFAULT_SALT_ROOT)
    parser.add_argument("--grains-dir", type=Path, default=DEFAULT_GRAINS_DIR)
    args = parser.parse_args(argv)

    if not args.salt_root.is_dir():
        parser.error(f"Salt root does not exist or is not a directory: {args.salt_root}")
    if not args.grains_dir.is_dir():
        parser.error(f"grain definitions directory does not exist: {args.grains_dir}")

    try:
        findings = lint(args.salt_root, args.grains_dir)
    except (OSError, RuntimeError) as exc:
        print(f"lint_grains.py: {exc}", file=sys.stderr)
        return 2

    if not findings:
        print("No grain inconsistencies found.")
        return 0

    counts = defaultdict(int)
    for finding in findings:
        counts[finding.severity] += 1
        print(f"{finding.severity:7} {finding.code}: {finding.message}")
        for detail in finding.details:
            print(f"         - {detail}")

    print(
        "\nSummary: "
        + ", ".join(f"{severity.lower()}={counts[severity]}" for severity in ("ERROR", "WARNING", "INFO") if counts[severity])
    )
    # Warnings are actionable inconsistencies; INFO entries document limits
    # of static analysis but do not make the command fail.
    return 1 if counts["ERROR"] or counts["WARNING"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
