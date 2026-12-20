#!/usr/bin/env python3
"""Automated version bump, validation, git tag, and push for HACS integration releases."""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

from extract_release_notes import extract_section

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHANGELOG_PATH = ROOT / "CHANGELOG.md"
SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-(beta|rc)(\.?)(\d+))?$")


def find_manifest_path() -> pathlib.Path:
    """Locate manifest.json for the single custom integration in this repository."""
    base = ROOT / "custom_components"
    domains = [p for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")]
    if len(domains) != 1:
        raise SystemExit(f"Expected exactly 1 integration under custom_components/, found {len(domains)}.")
    manifest_path = domains[0] / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"manifest.json not found at {manifest_path}")
    return manifest_path


def run_step(command: list[str], capture: bool = False) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command from the repository root and fail clearly on error."""
    result = subprocess.run(
        command,
        cwd=str(ROOT),
        text=True,
        capture_output=capture,
    )
    if result.returncode != 0:
        if capture:
            if result.stdout:
                print(result.stdout, file=sys.stderr)
            if result.stderr:
                print(result.stderr, file=sys.stderr)
        raise SystemExit(f"Command failed ({result.returncode}): {' '.join(command)}")
    return result


def compute_next_version(current_version: str, bump_target: str, is_beta_flag: bool) -> str:
    """Compute the next semantic version string using 2-digit HACS-safe pre-release tags."""
    if SEMVER_RE.match(bump_target):
        return bump_target

    match = SEMVER_RE.match(current_version)
    if not match:
        raise SystemExit(f"Unsupported current version format in manifest.json: {current_version}")

    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    prerelease_kind = match.group(4)
    has_legacy_dot = bool(match.group(5))
    prerelease_number = int(match.group(6)) if match.group(6) is not None else None

    if bump_target == "beta":
        if prerelease_kind == "beta" and has_legacy_dot:
            return f"{major}.{minor}.{patch}-rc01"
        if prerelease_kind == "beta" and prerelease_number is not None:
            if prerelease_number < 99:
                return f"{major}.{minor}.{patch}-beta{prerelease_number + 1:02d}"
            return f"{major}.{minor}.{patch}-rc01"
        if prerelease_kind == "rc" and prerelease_number is not None:
            if prerelease_number < 99:
                return f"{major}.{minor}.{patch}-rc{prerelease_number + 1:02d}"
            raise SystemExit(
                f"Reached maximum pre-release number ({current_version}). "
                "Release a stable version or bump patch/minor/major."
            )
        return f"{major}.{minor}.{patch + 1}-beta01"

    if bump_target == "rc":
        if prerelease_kind == "rc" and not has_legacy_dot and prerelease_number is not None:
            if prerelease_number < 99:
                return f"{major}.{minor}.{patch}-rc{prerelease_number + 1:02d}"
            raise SystemExit(
                f"Reached maximum pre-release number ({current_version}). "
                "Release a stable version or bump patch/minor/major."
            )
        if prerelease_kind is not None:
            return f"{major}.{minor}.{patch}-rc01"
        return f"{major}.{minor}.{patch + 1}-rc01"

    if bump_target == "stable":
        if prerelease_kind is not None:
            return f"{major}.{minor}.{patch}"
        return f"{major}.{minor}.{patch + 1}"

    if bump_target == "patch":
        next_base = f"{major}.{minor}.{patch + 1}"
    elif bump_target == "minor":
        next_base = f"{major}.{minor + 1}.0"
    elif bump_target == "major":
        next_base = f"{major + 1}.0.0"
    else:
        raise SystemExit(
            f"Invalid target '{bump_target}'. "
            "Use beta, rc, stable, patch, minor, major, or X.Y.Z[-betaNN|-rcNN]."
        )

    return f"{next_base}-beta01" if is_beta_flag else next_base


def update_manifest_version(manifest_path: pathlib.Path, next_version: str) -> None:
    """Update the version field inside manifest.json while preserving key order."""
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_data["version"] = next_version
    manifest_path.write_text(json.dumps(manifest_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bump manifest.json version, validate integration, commit, tag, and push a HACS release."
    )
    parser.add_argument(
        "target",
        help="Release target: beta, rc, stable, patch, minor, major, or an explicit version (e.g. 1.3.0-beta01).",
    )
    parser.add_argument(
        "--beta",
        action="store_true",
        help="Start a new -beta01 pre-release when using patch, minor, or major.",
    )
    parser.add_argument(
        "-m",
        "--message",
        default="",
        help="Optional short summary appended to the release commit message.",
    )
    parser.add_argument(
        "--no-push",
        action="store_true",
        help="Commit and tag locally without pushing to origin.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the next version and tag without modifying any files or git state.",
    )
    parser.add_argument(
        "--allow-branch",
        action="store_true",
        help="Allow releasing from a branch other than main.",
    )
    parser.add_argument(
        "--skip-changelog-check",
        action="store_true",
        help="Skip verifying that CHANGELOG.md contains an entry for the target version.",
    )
    args = parser.parse_args()

    branch = run_step(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture=True).stdout.strip()
    if branch != "main" and not args.allow_branch:
        raise SystemExit(f"Current branch is '{branch}'. Switch to 'main' or pass --allow-branch.")

    manifest_path = find_manifest_path()
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    current_version = str(manifest_data.get("version", "")).strip()
    next_version = compute_next_version(current_version, args.target, args.beta)
    tag_name = f"v{next_version}"

    existing_tag = subprocess.run(
        ["git", "rev-parse", "--verify", f"refs/tags/{tag_name}"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if existing_tag.returncode == 0:
        raise SystemExit(f"Tag {tag_name} already exists locally.")

    changelog_body = None
    if CHANGELOG_PATH.exists():
        changelog_body, _ = extract_section(CHANGELOG_PATH.read_text(encoding="utf-8"), tag_name)

    if args.dry_run:
        changelog_status = "present" if changelog_body else "missing"
        print(
            f"Dry run: {current_version} -> {next_version} "
            f"(tag {tag_name}, branch {branch}, CHANGELOG.md section: {changelog_status})"
        )
        return 0

    if not args.skip_changelog_check and not changelog_body:
        raise SystemExit(
            f"Missing changelog entry for [{tag_name}] in CHANGELOG.md. "
            f"Add a '## [{tag_name}] - YYYY-MM-DD' section before releasing."
        )

    print(f"Updating manifest.json version: {current_version} -> {next_version}")
    update_manifest_version(manifest_path, next_version)

    print("Running local validation (python3 scripts/validate.py)...")
    run_step([sys.executable, "scripts/validate.py"])

    commit_message = (
        f"Release {tag_name}: {args.message.strip()}" if args.message.strip() else f"Release {tag_name}"
    )

    print(f"Creating commit and annotated tag {tag_name}...")
    run_step(["git", "add", "-A"])
    run_step(["git", "commit", "-m", commit_message])
    run_step(["git", "tag", "-a", tag_name, "-m", f"Release {tag_name}"])

    if args.no_push:
        print(f"Created local release commit and tag {tag_name} (--no-push set).")
        return 0

    print(f"Pushing {branch} and {tag_name} to origin...")
    run_step(["git", "push", "origin", branch, tag_name])
    print(f"Release {tag_name} pushed. GitHub Actions will publish the GitHub / HACS release shortly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
