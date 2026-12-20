#!/usr/bin/env python3
"""Validate Home Assistant custom integration syntax, metadata, translations, and brand assets."""

from __future__ import annotations

import json
import pathlib
import py_compile
import re
import struct
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-(?:beta|rc)\d{2})?$")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF]")


def collect_keys(obj: object, prefix: str = "") -> set[str]:
    """Recursively collect dotted dictionary keys."""
    keys: set[str] = set()
    if isinstance(obj, dict):
        for key, value in obj.items():
            full = f"{prefix}.{key}" if prefix else str(key)
            keys.add(full)
            keys |= collect_keys(value, full)
    return keys


def find_domain_dir() -> pathlib.Path:
    """Locate the single integration directory under custom_components/."""
    base = ROOT / "custom_components"
    if not base.is_dir():
        raise SystemExit("ERROR: Missing custom_components/ directory.")
    domains = [p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")]
    if len(domains) != 1:
        raise SystemExit(
            f"ERROR: HACS requires exactly 1 integration under custom_components/, found {len(domains)}."
        )
    return domains[0]


def main() -> int:
    domain_dir = find_domain_dir()
    domain = domain_dir.name

    # 1. Python syntax and strict future annotations
    py_files = sorted(domain_dir.glob("*.py"))
    if not py_files:
        raise SystemExit(f"ERROR: No Python files found in {domain_dir}.")
    for py_file in py_files:
        py_compile.compile(str(py_file), doraise=True)
        content = py_file.read_text(encoding="utf-8")
        if "from __future__ import annotations" not in content:
            raise SystemExit(f"ERROR: Missing 'from __future__ import annotations' in {py_file.name}.")

    # 2. manifest.json and hacs.json
    manifest_path = domain_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("domain") != domain:
        raise SystemExit(f"ERROR: manifest.json domain '{manifest.get('domain')}' != '{domain}'.")
    version = str(manifest.get("version", "")).strip()
    if not SEMVER_RE.match(version):
        raise SystemExit(f"ERROR: Invalid SemVer version in manifest.json: '{version}'.")
    if manifest.get("quality_scale") != "platinum":
        raise SystemExit("ERROR: manifest.json must declare quality_scale 'platinum'.")
    for required_key in ("codeowners", "documentation", "issue_tracker"):
        if not manifest.get(required_key):
            raise SystemExit(f"ERROR: manifest.json is missing '{required_key}'.")

    hacs_path = ROOT / "hacs.json"
    hacs = json.loads(hacs_path.read_text(encoding="utf-8"))
    if not hacs.get("name"):
        raise SystemExit("ERROR: hacs.json must define 'name'.")

    # 3. Translations parity (strings.json == en.json == da.json)
    strings = json.loads((domain_dir / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((domain_dir / "translations" / "en.json").read_text(encoding="utf-8"))
    da = json.loads((domain_dir / "translations" / "da.json").read_text(encoding="utf-8"))
    s_keys = collect_keys(strings)
    en_keys = collect_keys(en)
    da_keys = collect_keys(da)
    if s_keys != en_keys:
        raise SystemExit(f"ERROR: strings.json and en.json keys differ: {sorted(s_keys ^ en_keys)}")
    if s_keys != da_keys:
        raise SystemExit(f"ERROR: strings.json and da.json keys differ: {sorted(s_keys ^ da_keys)}")

    icons_path = domain_dir / "icons.json"
    if icons_path.exists():
        json.loads(icons_path.read_text(encoding="utf-8"))

    # 4. Quality scale and local brand PNG assets
    if not (domain_dir / "quality_scale.yaml").is_file():
        raise SystemExit("ERROR: Missing quality_scale.yaml.")

    for filename, expected_dim in (("icon.png", 256), ("icon@2x.png", 512)):
        icon_path = domain_dir / "brand" / filename
        if not icon_path.is_file():
            raise SystemExit(f"ERROR: Missing brand/{filename}.")
        raw = icon_path.read_bytes()
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise SystemExit(f"ERROR: brand/{filename} is not a valid PNG file.")
        width, height, _, color_type = struct.unpack(">IIBB", raw[16:26])
        if (width, height, color_type) != (expected_dim, expected_dim, 6):
            raise SystemExit(
                f"ERROR: brand/{filename} must be {expected_dim}x{expected_dim} RGBA PNG "
                f"(got {width}x{height}, color_type={color_type})."
            )

    # 5. Zero emojis across repository text files
    for text_file in ROOT.rglob("*"):
        if ".git" in text_file.parts or not text_file.is_file():
            continue
        if text_file.suffix in {".py", ".json", ".yaml", ".yml", ".md"}:
            text = text_file.read_text(encoding="utf-8")
            if EMOJI_RE.search(text):
                raise SystemExit(f"ERROR: Emoji detected in {text_file.relative_to(ROOT)}.")

    print(
        f"Validation passed for {domain} v{version} "
        f"({len(py_files)} Python files, {len(s_keys)} translation keys, brand PNGs verified)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
