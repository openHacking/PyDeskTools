"""Local Git inspection and explicit index and commit actions."""

import hashlib
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pydesktools_sdk import CommandResult, PluginError


def obj(**fields):
    return {
        "type": "object",
        "properties": fields,
        "required": list(fields),
        "additionalProperties": False,
    }


STR = {"type": "string"}
INT = {"type": "integer"}
STRINGS = {"type": "array", "items": STR}
ROW = obj(
    path=STR,
    branch=STR,
    staged=INT,
    modified=INT,
    untracked=INT,
    conflicts=INT,
    ahead=INT,
    upstream=STR,
    oid=STR,
    files={"type": "array", "items": obj(xy=STR, name=STR, old=STR, group=STR)},
    snapshot=STR,
    omitted=INT,
    error=STR,
)


def parse_status(path, raw):
    row = dict(
        path=path,
        branch="",
        staged=0,
        modified=0,
        untracked=0,
        conflicts=0,
        ahead=-1,
        upstream="",
        oid="",
        files=[],
        snapshot=hashlib.sha256(raw).hexdigest(),
        omitted=0,
        error="",
    )
    records = iter(raw.decode("utf8").split("\0"))
    for record in records:
        if record.startswith("# branch.head "):
            row["branch"] = record[14:]
        elif record.startswith("# branch.upstream "):
            row["upstream"] = record.removeprefix("# branch.upstream ")
        elif record.startswith("# branch.oid "):
            row["oid"] = record.removeprefix("# branch.oid ")
        elif record.startswith("# branch.ab "):
            row["ahead"] = int(record.split()[2])
        elif record.startswith(("1 ", "2 ", "u ", "? ")):
            kind = record[0]
            fields = record.split(" ", {"1": 8, "2": 9, "u": 10, "?": 1}[kind])
            name = fields[-1]
            old = next(records) if kind == "2" else ""
            xy = "??" if kind == "?" else fields[1]
            group = {"?": "untracked", "u": "conflicts"}.get(kind, "tracked")
            if group == "tracked":
                row["staged"] += xy[0] != "."
                row["modified"] += xy[1] != "."
            else:
                row[group] += 1
            if len(row["files"]) < 500:
                row["files"].append(dict(xy=xy, name=name, old=old, group=group))
            else:
                row["omitted"] += 1
    return row


def git(path, *args, allow_difference=False):
    if not (Path(path) / ".git").exists():
        raise ValueError("Missing directory or Git root")
    env = os.environ.copy()
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        env.pop(key, None)
    result = subprocess.run(
        ["git", "--literal-pathspecs", "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
        cwd=path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
        env={**env, "GIT_TERMINAL_PROMPT": "0"},
    )
    if result.returncode and not (allow_difference and result.returncode == 1):
        raise ValueError(
            (result.stderr or result.stdout).decode("utf8", "replace").strip()[:1500]
            or "Git failed"
        )
    return result.stdout


def scan(path):
    try:
        return parse_status(
            path, git(path, "status", "--porcelain=v2", "--branch", "-z", "--untracked-files=all")
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return dict(parse_status(path, b""), error=str(exc))


def operate(command, args):
    path = args["path"]
    row = scan(path)
    if row["error"] or row["snapshot"] != args["snapshot"]:
        raise ValueError(row["error"] or "Repository changed. Refresh and review changes again.")
    if command == "push":
        if row["ahead"] <= 0 or not row["upstream"] or not row["oid"]:
            raise ValueError("No outgoing commits. Refresh the repository.")
        # Resolve the configured tracking ref even when the remote branch has another name.
        target = (
            git(
                path,
                "for-each-ref",
                "--format=%(upstream:remotename)%00%(upstream:remoteref)",
                "refs/heads/" + row["branch"],
            )
            .decode()
            .strip()
            .split("\0")
        )
        if len(target) != 2 or target[0] in ("", ".") or not target[1].startswith("refs/heads/"):
            raise ValueError("Set a remote upstream branch before pushing.")
        remote, ref = target
        if remote + "/" + ref.removeprefix("refs/heads/") != row["upstream"]:
            raise ValueError("Upstream changed. Refresh and review the destination.")
        if len(git(path, "remote", "get-url", "--push", "--all", "--", remote).splitlines()) != 1:
            raise ValueError("Multiple push destinations. Review your Git remote configuration.")
        try:
            git(
                path,
                "push",
                "--no-follow-tags",
                "--recurse-submodules=no",
                "--",
                remote,
                row["oid"] + ":" + ref,
            )
        except ValueError as exc:
            # Transport errors can include credential-bearing URLs.
            reason = str(exc).lower()
            if "rejected" in reason or "non-fast-forward" in reason:
                raise ValueError(
                    "Push rejected. Check remote changes and branch protection."
                ) from None
            raise ValueError(
                "Push failed. Check the network, Git credentials and write access."
            ) from None
        return {"row": scan(path)}
    if command in ("stage_all", "commit_all"):
        if row["conflicts"] or row["omitted"] or not (row["modified"] or row["untracked"]):
            raise ValueError("Refresh and review all changes before staging.")
        if command == "commit_all" and (row["staged"] or not args["message"].strip()):
            raise ValueError("Review the index and enter a commit message.")
        # Only include paths from the reviewed snapshot, even if more files appear.
        names = [f["name"] for f in row["files"] if f["xy"][1] != "."]
        names.extend(f["old"] for f in row["files"] if f["xy"][1] == "R")
        git(path, "add", "-A", "--", *names)
        if command == "stage_all":
            return {"row": scan(path)}
        row = scan(path)
        if row["error"] or row["modified"] or row["untracked"]:
            raise ValueError("Changes remain after staging. Refresh and review the index.")
    if command in ("commit", "commit_all"):
        message = args["message"].strip()
        if not message or not row["staged"] or row["conflicts"] or row["omitted"]:
            raise ValueError("Review all staged files and enter a commit message.")
        git(path, "commit", "-m", message)
    else:
        name, group = args["name"], args["group"]
        item = next((f for f in row["files"] if f["name"] == name), None)
        if not item or group not in ("staged", "changes", "conflicts"):
            raise ValueError("Select a changed file.")
        staged = group == "staged"
        if item["group"] == "conflicts":
            if group != "conflicts" or command != "diff":
                raise ValueError("Resolve conflicts in your editor.")
        elif (
            group == "conflicts"
            or (staged and item["xy"][0] in ".?")
            or (not staged and item["xy"][1] == ".")
        ):
            raise ValueError("Selection changed. Refresh the repository.")
        names = [name]
        if item["old"] and item["xy"][0 if staged else 1] == "R":
            names.append(item["old"])
        if command == "diff":
            options = ["diff", "--no-ext-diff", "--no-textconv", "--no-color"]
            if item["group"] == "untracked":
                raw = git(
                    path, *options, "--no-index", "--", os.devnull, name, allow_difference=True
                )
            else:
                raw = git(path, *options, *(["--cached"] if staged else []), "--", *names)
            body = raw[:120000].decode("utf8", "replace")
            if len(raw) > 120000:
                body += "\n… Diff truncated …"
            return {"body": body}
        if command == "stage" and not staged:
            git(path, "add", "--", *names)
        elif command == "unstage" and staged:
            git(path, "reset", "-q", "--", *names)
        else:
            raise ValueError("Invalid index operation.")
    return {"row": scan(path)}


class GitOverview:
    def activate(self, context):
        pass

    def describe(self):
        commands = []
        for action in (
            "scan",
            "diff",
            "stage",
            "unstage",
            "commit",
            "stage_all",
            "commit_all",
            "push",
        ):
            read = action in ("scan", "diff")
            fields: dict = {"path": STR, "snapshot": STR}
            if action == "scan":
                fields = {"paths": STRINGS}
            elif action in ("commit", "commit_all"):
                fields["message"] = STR
            elif action not in ("stage_all", "push"):
                fields.update(name=STR, group=STR)
            output = {"scan": obj(rows={"type": "array", "items": ROW}), "diff": obj(body=STR)}.get(
                action, obj(row=ROW)
            )
            commands.append(
                dict(
                    id=action,
                    title="Git Overview" if action == "scan" else action.title(),
                    description="Git " + action,
                    effects="external" if action == "push" else "read" if read else "write",
                    retry="safe" if read else "manual",
                    timeout_ms=120000,
                    input_schema=obj(**fields),
                    output_schema=output,
                )
            )
        return {"commands": commands}

    def invoke(self, command_id, arguments, context):
        if command_id != "scan":
            context.cancellation.raise_if_cancelled()
            try:
                return CommandResult(operate(command_id, arguments))
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                raise PluginError("git_failed", str(exc)) from exc

        def inspect(path):
            context.cancellation.raise_if_cancelled()
            return scan(path)

        with ThreadPoolExecutor(max_workers=3) as pool:
            rows = list(pool.map(inspect, arguments["paths"]))
        return CommandResult({"rows": rows})

    def deactivate(self):
        pass


def create_plugin():
    return GitOverview()
