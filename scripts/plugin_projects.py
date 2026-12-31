"""Shared first-party plugin selection for development, CI and release builds."""

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def catalog(root=ROOT):
    entries = json.loads((root / "src/pydesktools/bundles/catalog.json").read_text("utf-8"))
    if not entries:
        raise ValueError("Empty first-party plugin catalog")
    for slug, entry in entries.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError(f"Invalid plugin directory: {slug}")
        project = root / "plugins" / slug / "pyproject.toml"
        metadata = tomllib.loads(project.read_text("utf-8"))["project"]
        if metadata["name"] != f"pydesk-{slug}" or metadata["version"] != entry["version"]:
            raise ValueError(f"{project} does not match the plugin catalog")
    return entries


def select(entries, profile):
    if profile == "platform":
        return {k: v for k, v in entries.items() if v.get("platform_tests")}
    if profile == "headless":
        return {k: v for k, v in entries.items() if not v.get("desktop_only")}
    return entries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "build", "test"])
    parser.add_argument("--profile", choices=["desktop", "headless", "platform"], default="desktop")
    parser.add_argument("--ui", default="../PyDeskUI")
    args = parser.parse_args()
    plugins = select(catalog(), args.profile)
    packages = ["packages/pydesktools-sdk", "packages/pydesktools-runtime"]
    packages.extend(f"plugins/{slug}" for slug in plugins)

    def run(module, *params):
        subprocess.run([sys.executable, "-m", module, *params], cwd=ROOT, check=True)

    if args.action == "install":
        deps = []
        if args.profile == "desktop":
            packages.extend([args.ui, ".[dev]"])
        else:
            deps.append("pytest")
            if args.profile == "headless":
                deps.extend(["build", "twine"])
        run("pip", "install", *deps, *(arg for path in packages for arg in ("-e", path)))
    elif args.action == "build":
        for project in packages:
            run("build", project)
    else:
        run("pytest", "tests/test_platforms.py", *(entry["tests"] for entry in plugins.values()))


if __name__ == "__main__":
    main()
