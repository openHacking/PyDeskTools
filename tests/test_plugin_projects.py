import json
import sys

import pytest

from scripts import plugin_projects


def test_new_plugin_enters_all_selected_jobs(tmp_path, monkeypatch):
    catalog = tmp_path / "src/pydesktools/bundles/catalog.json"
    catalog.parent.mkdir(parents=True)
    entry = dict(name="Sample", version="1.0", tests="tests/test_sample.py", platform_tests=True)
    catalog.write_text(json.dumps({"sample": entry}))
    package = tmp_path / "plugins/sample/pyproject.toml"
    package.parent.mkdir(parents=True)
    package.write_text('[project]\nname="pydesk-sample"\nversion="1.0"\n')
    read = plugin_projects.catalog
    monkeypatch.setattr(plugin_projects, "catalog", lambda: read(tmp_path))
    calls = []
    monkeypatch.setattr(plugin_projects.subprocess, "run", lambda args, **kw: calls.append(args))
    for profile in ("desktop", "headless", "platform"):
        for action in ("install", "build", "test"):
            calls.clear()
            monkeypatch.setattr(sys, "argv", ["plugin_projects.py", action, "--profile", profile])
            plugin_projects.main()
            expected = entry["tests"] if action == "test" else "plugins/sample"
            assert any(expected in args for args in calls)
    package.write_text('[project]\nname="pydesk-sample"\nversion="2.0"\n')
    with pytest.raises(ValueError, match="catalog"):
        read(tmp_path)


def test_catalog_profiles():
    entries = plugin_projects.catalog()
    for slug, entry in entries.items():
        assert (plugin_projects.ROOT / entry["tests"]).is_file()
        assert (slug in plugin_projects.select(entries, "headless")) == (
            not entry.get("desktop_only")
        )
        assert (slug in plugin_projects.select(entries, "platform")) == bool(
            entry.get("platform_tests")
        )
