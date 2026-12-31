import subprocess

import pytest
from pydesk_git_overview import parse_status, scan


def test_real_status(tmp_path):
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)

    git("init", "-q")
    file = tmp_path / "a b"
    file.write_text("one")
    git("add", ".")
    file.write_text("two")
    (tmp_path / "new").write_text("new")
    row = scan(str(tmp_path))
    assert row["staged"] == row["modified"] == row["untracked"] == 1
    assert row["ahead"] == -1
    assert [f["name"] for f in row["files"]] == ["a b", "new"]


def test_conflict_rename_and_ahead():
    row = parse_status(
        "repo",
        b"# branch.head main\0# branch.ab +3 -2\0"
        b"2 R. N... 1 2 3 a b R100 new name\0old name\0"
        b"u UU N... 1 2 3 4 a b c conflict\0",
    )
    assert row["files"][0]["old"] == "old name" and row["files"][1]["group"] == "conflicts"
    assert (row["branch"], row["ahead"], row["conflicts"], row["staged"]) == ("main", 3, 1, 1)


def test_partial_stage_stale_commit_and_literal_paths(tmp_path):
    from pydesk_git_overview import operate

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path)

    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.org")
    file = tmp_path / "a[1].txt"
    file.write_text("base\n")
    git("add", ".")
    git("commit", "-qm", "base")
    file.write_text("stage\n")
    (tmp_path / "a1.txt").write_text("other")
    path = str(tmp_path)
    args = dict(path=path, snapshot=scan(path)["snapshot"], name=file.name, group="changes")
    row = operate("stage", args)["row"]
    assert row["staged"] == 1 and row["untracked"] == 1
    file.write_text("local\n")
    args["snapshot"] = scan(path)["snapshot"]
    assert "+local" in operate("diff", args)["body"]
    args["group"] = "staged"
    assert "+stage" in operate("diff", args)["body"]
    args["message"] = "staged only"
    git("add", "a1.txt")
    with pytest.raises(ValueError, match="changed"):
        operate("commit", args)
    git("reset", "-q", "--", "a1.txt")
    args["snapshot"] = scan(path)["snapshot"]
    operate("commit", args)
    assert git("show", "HEAD:a[1].txt") == b"stage\n"
    assert file.read_text() == "local\n"
    assert scan(path)["untracked"] == 1


def test_stage_all_and_protect_partial_index(tmp_path):
    from pydesk_git_overview import operate

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    path = str(tmp_path)
    (tmp_path / "a").write_text("staged")
    (tmp_path / "b").write_text("new")
    args = dict(path=path, snapshot=scan(path)["snapshot"])
    assert operate("stage_all", args)["row"]["staged"] == 2
    (tmp_path / "a").write_text("working")
    with pytest.raises(ValueError, match="Review the index"):
        operate("commit_all", dict(path=path, snapshot=scan(path)["snapshot"], message="test"))
    assert subprocess.check_output(["git", "-C", path, "show", ":a"]) == b"staged"
