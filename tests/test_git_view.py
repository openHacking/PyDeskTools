import pytest

from pydesktools.git_overview import open_vscode, workspace_paths


def test_jsonc_and_local_uri(tmp_path):
    workspace = tmp_path / "test.code-workspace"
    folder = tmp_path / "my repo"
    workspace.write_text(
        '\ufeff{// note\n"folders":[{"path":"my repo"}, /* same */'
        '{"uri":"' + folder.as_uri() + '"}, {"path":"other"},],}'
    )
    assert workspace_paths(workspace) == [str(folder), str(tmp_path / "other")]
    workspace.write_text('{"folders":[{"uri":"vscode-remote://ssh/path"}]}')
    with pytest.raises(ValueError):
        workspace_paths(workspace)


def test_open_code(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("shutil.which", lambda name: "/bin/code")
    monkeypatch.setattr("subprocess.Popen", calls.append)
    open_vscode(str(tmp_path))
    assert calls == [["/bin/code", "--new-window", str(tmp_path)]]
