"""Host UI and local VS Code workspace import for the Git worker."""

import json
import re
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from urllib.parse import urlsplit
from urllib.request import url2pathname

from pydeskui import (
    Button,
    DetailView,
    Entry,
    Frame,
    Label,
    SearchEntry,
    SegmentedControl,
    Toolbar,
    Tree,
)


def workspace_paths(file):
    # Keep quoted strings intact while removing JSONC comments and trailing commas.
    quoted = r'"(?:\\.|[^"\\])*"'
    source = Path(file).read_text(encoding="utf-8-sig")
    source = re.sub(
        quoted + r"|//[^\n]*|/\*.*?\*/",
        lambda m: m[0] if m[0].startswith('"') else " ",
        source,
        flags=re.S,
    )
    source = re.sub(quoted + r"|,(?=\s*[\]}])", lambda m: "" if m[0] == "," else m[0], source)
    data = json.loads(source)
    folders = data.get("folders") if isinstance(data, dict) else None
    if not isinstance(folders, list) or not folders:
        raise ValueError("No workspace folders")
    paths = []
    for item in folders:
        if not isinstance(item, dict):
            raise ValueError("Invalid workspace folder")
        path = item.get("path")
        if not path and isinstance(item.get("uri"), str):
            uri = urlsplit(item["uri"])
            if uri.scheme == "file" and uri.netloc in ("", "localhost"):
                path = url2pathname(uri.path)
        if not isinstance(path, str) or not path:
            raise ValueError("Only local workspace folders are supported")
        paths.append(str((Path(file).parent / Path(path).expanduser()).resolve()))
    return list(dict.fromkeys(paths))


def open_vscode(path):
    if not Path(path).is_dir():
        raise FileNotFoundError(path)
    code = shutil.which("code")
    if code:
        subprocess.Popen([code, "--new-window", path])
    elif sys.platform == "darwin":
        subprocess.run(["open", "-b", "com.microsoft.VSCode", path], check=True)
    else:
        raise FileNotFoundError("VS Code (code)")


class GitOverviewView(Frame):
    def __init__(self, master, *, translate, theme, store, scan, error, run, confirm, notify):
        super().__init__(master, theme=theme, padding=24)
        self.t, self.store, self.scan, self.error = translate, store, scan, error
        self.run, self.confirm = run, confirm
        self.notify = notify
        self.nodes = {}
        self.drafts = {}
        self.active = None
        self.pending = None
        self.loaded = None
        self.paths = store.setting("host", "git_paths", [])
        self.rows: dict[str, dict] = {}
        self.busy = False
        header = Toolbar(self, theme=theme)
        header.pack(fill="x", pady=(0, 16))
        Label(header, text=self.t("Git Overview"), variant="title", theme=theme).pack(side="left")
        self.buttons = []
        for title, action in [
            ("Refresh", scan),
            ("Add folder", self.add_folder),
            ("Import workspace", self.import_workspace),
        ]:
            button = Button(
                header,
                text=self.t(title),
                command=action,
                theme=theme,
                variant="primary" if title == "Refresh" else "ghost",
            )
            button.pack(side="right", padx=3)
            self.buttons.append(button)
        filters = Toolbar(self, theme=theme)
        filters.pack(fill="x", pady=(0, 12))
        self.mode = tk.StringVar(self, "all")
        SegmentedControl(
            filters,
            values=tuple(
                (key, self.t(title))
                for key, title in [("all", "All"), ("dirty", "Uncommitted"), ("ahead", "Unpushed")]
            ),
            variable=self.mode,
            command=self.render,
            theme=theme,
        ).pack(side="left")
        self.search = SearchEntry(
            filters,
            placeholder=self.t("Search projects"),
            on_change=self.render,
            debounce_ms=0,
            theme=theme,
        )
        self.search.pack(side="right", fill="x", expand=True, padx=(12, 0))
        self.summary = Label(self, variant="muted", theme=theme, text="")
        self.summary.pack(anchor="w", pady=(0, 10))
        split = ttk.Panedwindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)
        host = Frame(split, theme=theme)
        host.configure(width=320)
        host.columnconfigure(0, weight=1)
        host.rowconfigure(0, weight=1)
        split.add(host, weight=1)
        right = Frame(split, theme=theme, padding=(12, 0, 0, 0))
        split.add(right, weight=3)
        self.table = Tree(host, selectmode="browse", height=9, theme=theme)
        self.table.column("#0", width=310, minwidth=285)
        self.table.grid(row=0, column=0, sticky="nsew")
        dark = theme.mode == "dark"
        for tag, color in [
            ("add", "#73d98c" if dark else "#147536"),
            ("delete", "#ff8982" if dark else "#b72222"),
            ("edit", "#e7b568" if dark else "#975b07"),
            ("group", theme.tokens["muted_foreground"]),
        ]:
            self.table.tag_configure(tag, foreground=color)
        for axis, orient, r, c, sticky in [
            ("x", "horizontal", 1, 0, "ew"),
            ("y", "vertical", 0, 1, "ns"),
        ]:
            bar = ttk.Scrollbar(
                host,
                orient="horizontal" if axis == "x" else "vertical",
                command=getattr(self.table, axis + "view"),
                style=theme.name(orient.title() + ".TScrollbar"),
            )
            bar.grid(row=r, column=c, sticky=sticky)
            if axis == "x":
                self.table.configure(xscrollcommand=bar.set)
            else:
                self.table.configure(yscrollcommand=bar.set)
        top = Toolbar(right, theme=theme)
        top.pack(fill="x", pady=(0, 8))
        self.action = Button(top, text=self.t("Stage"), command=self.change_index, theme=theme)
        self.push = Button(
            top, text=self.t("Push"), command=self.request_push, variant="primary", theme=theme
        )
        self.push.pack(side="right", padx=(8, 0))
        self.action.pack(side="right")
        self.repo = Label(top, text="", variant="section", theme=theme)
        self.repo.pack(side="left", fill="x", expand=True)
        commit_bar = Toolbar(right, theme=theme)
        commit_bar.pack(fill="x", pady=(0, 12))
        self.commit = Button(
            commit_bar,
            text=self.t("Commit staged"),
            variant="primary",
            command=self.request_commit,
            theme=theme,
        )
        self.commit.pack(side="right", padx=(8, 0))
        self.message = Entry(
            commit_bar, placeholder=self.t("Commit message"), theme=theme, width=16
        )
        self.message.pack(side="left", fill="x", expand=True)
        self.message.variable.trace_add("write", lambda *_: self.sync())
        self.detail = DetailView(right, theme=theme)
        self.detail.pack(fill="both", expand=True)
        self.detail.title.configure(width=1, anchor="w")
        self.detail.title.grid_configure(sticky="ew")
        self.detail.text.configure(width=30, height=10)
        for tag, bg, fg in [
            ("plus", "#17392a" if dark else "#ddf7e5", "#96ecad" if dark else "#135c2f"),
            ("minus", "#462327" if dark else "#ffe4e4", "#ffa7a7" if dark else "#9e2028"),
            ("hunk", "#20364e" if dark else "#e3effc", "#99ccff" if dark else "#18548e"),
        ]:
            self.detail.text.tag_configure(tag, background=bg, foreground=fg)
        self.table.bind("<<TreeviewSelect>>", self.inspect, add="+")
        self.table.bind("<Double-Button-1>", self.double_click)
        self.table.bind(
            "<Return>", lambda e: self.launch() if self.node() in self.rows else self.inspect()
        )
        self.table.bind("<Button-3>", self.popup)
        if sys.platform == "darwin":
            self.table.bind("<Button-2>", self.popup)
            self.table.bind("<Control-Button-1>", self.popup)
        self.menu = tk.Menu(self, tearoff=False)
        self.menu.add_command(label=self.t("Open with VS Code"), command=self.launch)
        self.menu.add_command(label=self.t("Open with PyDeskTools"), command=self.open_internal)
        self.menu.add_command(label=self.t("Copy Path"), command=self.copy_path)
        self.menu.add_separator()
        self.menu.add_command(label=self.t("Remove from list"), command=self.remove)
        self.render()

    def set_busy(self, busy):
        if busy and not self.busy and self.paths and not self.rows:
            self.summary.configure(text=self.t("Refreshing…"))
        self.busy = busy
        self.sync()
        if not busy and self.pending and self.pending != self.loaded:
            self.after_idle(self.load_diff)
        for button in self.buttons:
            button.state(["disabled" if busy else "!disabled"])
        self.menu.entryconfigure("end", state="disabled" if busy else "normal")

    def save(self, paths):
        self.paths = list(dict.fromkeys(paths))
        self.store.set_setting("host", "git_paths", self.paths)
        self.rows = {k: v for k, v in self.rows.items() if k in self.paths}
        self.render()
        self.scan()

    def import_workspace(self, file=None):
        file = file or filedialog.askopenfilename(
            parent=self, filetypes=[("VS Code", "*.code-workspace")]
        )
        if file:
            try:
                self.save([*self.paths, *workspace_paths(file)])
            except (OSError, ValueError, RuntimeError) as exc:
                self.error(str(exc))

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self)
        if folder:
            self.save([*self.paths, str(Path(folder).resolve())])

    def node(self):
        selection = self.table.selection()
        return selection[0] if selection else None

    def selected(self):
        return self.nodes.get(self.node(), (None, None, None))[0]

    def copy_path(self):
        if path := self.selected():
            try:
                self.clipboard_clear()
                self.clipboard_append(path)
            except tk.TclError as exc:
                self.error(str(exc))
                return
            self.notify(self.t("Copied to clipboard"))

    def remove(self):
        if not self.busy and self.selected():
            self.save([p for p in self.paths if p != self.selected()])

    def launch(self):
        if path := self.selected():
            try:
                open_vscode(path)
            except (OSError, subprocess.SubprocessError) as exc:
                self.error(str(exc))

    def double_click(self, event):
        if path := self.table.identify_row(event.y):
            self.table.selection_set(path)
            if path in self.rows:
                self.launch()
            else:
                self.table.item(path, open=not self.table.item(path, "open"))
        return "break"

    def popup(self, event):
        if path := self.table.identify_row(event.y):
            self.table.selection_set(path)
            self.menu.tk_popup(event.x_root, event.y_root)
        return "break"

    def open_internal(self):
        if path := self.selected():
            self.table.item(path, open=True)
            self.table.selection_set(path)
            self.inspect()

    def sync(self):
        row = self.rows.get(self.active) if self.active else None
        count = max(0, row["ahead"]) if row else 0
        self.push.configure(text=self.t("Push") + (" ↑" + str(count) if count else ""))
        self.push.state(["!disabled" if count and not self.busy else "disabled"])
        bulk = bool(
            row
            and not self.pending
            and not row["omitted"]
            and not row["conflicts"]
            and (row["modified"] or row["untracked"])
            and self.nodes.get(self.node(), (None, None, None))[1] in (None, "changes")
        )
        self.commit_all = bulk and not row["staged"] if row else False
        self.commit.configure(
            text=self.t("Stage all and commit" if self.commit_all else "Commit staged")
        )
        can_commit = bool(
            row
            and (row["staged"] or self.commit_all)
            and not row["conflicts"]
            and not row["omitted"]
            and self.message.variable.get().strip()
        )
        self.commit.state(["!disabled" if can_commit and not self.busy else "disabled"])
        can_stage = bulk or (self.pending and self.pending[1] != "conflicts")
        self.action.state(["!disabled" if can_stage and not self.busy else "disabled"])
        self.action.configure(
            text=self.t(
                "Stage all"
                if not self.pending
                else "Unstage"
                if self.pending[1] == "staged"
                else "Stage"
            )
        )

    def arguments(self):
        assert self.pending is not None
        path, group, name = self.pending
        return dict(path=path, group=group, name=name, snapshot=self.rows[path]["snapshot"])

    def change_index(self):
        if self.busy or not self.active or self.action.instate(["disabled"]):
            return
        if not self.pending:
            row = self.rows[self.active]
            args = dict(path=self.active, snapshot=row["snapshot"])
            self.confirm(
                self.bulk_prompt(row, "Stage all {count} files?"),
                lambda: self.run("stage_all", args),
            )
        else:
            self.run("unstage" if self.pending[1] == "staged" else "stage", self.arguments())

    def bulk_prompt(self, row, title):
        names = [f["name"] for f in row["files"] if f["xy"][1] != "."]
        preview = "\n".join(names[:6])
        if len(names) > 6:
            preview += f"\n… +{len(names) - 6}"
        return (
            self.t(title).format(count=len(names))
            + f"\n{row['path']}  ·  {row['branch']}\n\n"
            + preview
        )

    def request_push(self):
        if not self.active or self.push.instate(["disabled"]):
            return
        row = self.rows[self.active]
        args = dict(path=self.active, snapshot=row["snapshot"])
        prompt = self.t("Push {count} commits to {target}?").format(
            count=row["ahead"], target=row["upstream"]
        )
        prompt += f"\n\n{self.active}\n{row['branch']}  ·  {row['oid'][:10]}  →  {row['upstream']}"
        self.confirm(prompt, lambda: self.run("push", args))

    def request_commit(self):
        if not self.active or self.commit.instate(["disabled"]):
            return
        row = self.rows[self.active]
        args = dict(
            path=self.active, snapshot=row["snapshot"], message=self.message.variable.get().strip()
        )
        if self.commit_all:
            prompt = self.bulk_prompt(
                row, "Stage and commit all {count} files, including new files?"
            )
            self.confirm(prompt + "\n\n" + args["message"], lambda: self.run("commit_all", args))
            return
        prompt = self.t("Commit {count} staged files?").format(count=row["staged"])
        prompt += f"\n{self.active}  ·  {row['branch']}\n\n{args['message']}"
        self.confirm(prompt, lambda: self.run("commit", args))

    def inspect(self, *_):
        path, group, name = self.nodes.get(self.node(), (None, None, None))
        if self.active != path:
            if self.active:
                self.drafts[self.active] = self.message.variable.get()
            self.active = path
            self.message.variable.set(self.drafts.get(path, ""))
        self.pending = (path, group, name) if name else None
        self.sync()
        row = self.rows.get(path)
        if not row:
            self.repo.configure(text=self.t("Git Overview"))
            self.detail.set_content("", self.t("Select a repository or file"))
            self.loaded = None
            return
        self.repo.configure(text=Path(path).name + "  ·  " + row["branch"])
        if name:
            if self.pending != self.loaded:
                self.loaded = None
                self.detail.set_content(name, self.t("Refreshing…"))
                self.after_idle(self.load_diff)
            return
        self.loaded = None
        body = (
            row["error"]
            or "\n".join(f["xy"] + "  " + f["name"] for f in row["files"])
            or self.t("No uncommitted changes")
        )
        if row["omitted"]:
            body += "\n" + self.t("Showing the first 500 files. Commit disabled.")
        self.detail.set_content(path, body, "code")

    def load_diff(self):
        if self.pending and not self.busy and self.pending != self.loaded:
            self.requested = self.pending
            self.run("diff", self.arguments())

    def show_diff(self, body):
        if self.pending != self.requested:
            return
        self.loaded = self.pending
        _, group, name = self.pending
        self.detail.set_content(
            self.t("Staged" if group == "staged" else "Changes") + "  ·  " + name,
            body or self.t("No text changes"),
            "code",
        )
        text = self.detail.text
        for i, line in enumerate(body.split("\n"), 1):
            tag = {"+": "plus", "-": "minus", "@": "hunk"}.get(line[:1])
            if tag:
                text.tag_add(tag, f"{i}.0", f"{i}.end+1c")
        text.yview_moveto(0)
        text.xview_moveto(0)

    def set_result(self, data, command="scan"):
        if command == "diff":
            self.show_diff(data["body"])
            return
        if command == "scan":
            self.rows = {row["path"]: row for row in data["rows"]}
        else:
            row = data["row"]
            self.rows[row["path"]] = row
            if command in ("commit", "commit_all"):
                self.drafts.pop(row["path"], None)
                if self.active == row["path"]:
                    self.message.variable.set("")
        self.loaded = None
        self.render()

    def render(self, *_):
        previous = self.nodes.get(self.node())
        collapsed = {
            iid for iid in self.nodes if not self.table.item(iid, "open") and not self.nodes[iid][2]
        }
        self.nodes = {}
        self.table.delete(*self.table.get_children())
        rows = list(self.rows.values())
        dirty = sum(bool(r["files"]) for r in rows)
        failed = sum(bool(r["error"]) for r in rows)
        self.summary.configure(
            text=self.t(
                "{total} projects   ·   {dirty} uncommitted   ·   {failed} unavailable"
            ).format(total=len(self.paths), dirty=dirty, failed=failed)
            if self.paths
            else self.t("Import a .code-workspace or add a Git folder")
        )
        if len(rows) != len(self.paths):
            self.summary.configure(text=self.t("Refreshing…") if self.busy else self.t("Refresh"))
        for row in sorted(rows, key=lambda r: (not r["files"], not r["error"], r["ahead"] <= 0)):
            path = row["path"]
            if self.search.get().casefold() not in path.casefold():
                continue
            if (
                self.mode.get() == "dirty"
                and not row["files"]
                or self.mode.get() == "ahead"
                and row["ahead"] <= 0
            ):
                continue
            title = Path(path).name + "   " + row["branch"]
            if row["error"]:
                title += "   ! " + self.t("Unavailable")
            elif row["files"]:
                title += f"   ● {len(row['files']) + row['omitted']}"
            else:
                title += "   ✓"
            if row["ahead"] > 0:
                title += f"   ↑{row['ahead']}"
            self.table.insert("", "end", iid=path, text=title, open=path not in collapsed)
            self.nodes[path] = (path, None, None)
            for key, label in [
                ("conflicts", "Conflicts"),
                ("staged", "Staged Changes"),
                ("changes", "Changes"),
            ]:
                items = []
                for f in row["files"]:
                    if f["group"] == "conflicts":
                        if key == "conflicts":
                            items.append(("!", f))
                    elif key == "staged" and f["xy"][0] not in ".?":
                        items.append((f["xy"][0], f))
                    elif key == "changes" and f["xy"][1] != ".":
                        items.append(("U" if f["xy"] == "??" else f["xy"][1], f))
                if not items:
                    continue
                node = key + ":" + path
                self.nodes[node] = (path, key, None)
                self.table.insert(
                    path,
                    "end",
                    iid=node,
                    text=self.t(label) + f"   {len(items)}",
                    open=node not in collapsed,
                    tags=("group",),
                )
                for status, f in items:
                    file = Path(f["name"])
                    label = status + "   " + file.name
                    if file.parent != Path("."):
                        label += "    " + str(file.parent)
                    tag = "add" if status in "AU" else "delete" if status in "D!" else "edit"
                    child = self.table.insert(node, "end", text=label, tags=(tag,))
                    self.nodes[child] = (path, key, f["name"])
        target = next((k for k, v in self.nodes.items() if v == previous), None)
        if not target and previous and previous[0] in self.nodes:
            target = previous[0]
        if not target and not previous:
            target = next(
                (k for k, v in self.nodes.items() if v[2] and v[0] not in collapsed), None
            )
        if not target:
            target = next(iter(self.nodes), None)
        if target:
            self.table.selection_set(target)
            self.table.see(target)
        self.inspect()
