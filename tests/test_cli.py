import os

import pytest

from renux.cli import main


def _make_files(tmp_path, names):
    for name in names:
        (tmp_path / name).touch()


def test_headless_dry_run_does_not_rename(tmp_path, monkeypatch):
    """`--dry-run` should preview the rename without touching any files."""
    _make_files(tmp_path, ["foo1.txt", "foo2.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "foo", "bar", "--dry-run"])

    main()

    assert sorted(os.listdir(tmp_path)) == ["foo1.txt", "foo2.txt"]


@pytest.mark.parametrize(
    "pattern, replacement, message",
    [(r"a\d", "c", "duplicate"), ("^a1", "b", "`b.txt` already exists")],
)
def test_headless_dry_run_reports_conflicts(
    tmp_path, monkeypatch, capsys, pattern, replacement, message
):
    """`--dry-run` should fail for renames that `--yes` would refuse."""
    _make_files(tmp_path, ["a1.txt", "a2.txt", "b.txt"])
    args = ["renux", str(tmp_path), pattern, replacement, "--exclude", "b.txt"]

    monkeypatch.setattr("sys.argv", [*args, "--dry-run"])
    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    output = capsys.readouterr().out
    assert "a1.txt -> " in output
    assert message in output


def test_headless_yes_applies_rename(tmp_path, monkeypatch):
    """`--yes` should apply the rename immediately without opening the TUI."""
    _make_files(tmp_path, ["foo1.txt", "foo2.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "foo", "bar", "--yes"])

    main()

    assert sorted(os.listdir(tmp_path)) == ["bar1.txt", "bar2.txt"]


def test_headless_prints_brackets_literally(tmp_path, monkeypatch, capsys):
    """Square brackets in file names should not be treated as markup."""
    _make_files(tmp_path, ["a[red]b.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "^a", "z", "--dry-run"])
    main()
    assert "a[red]b.txt -> z[red]b.txt" in capsys.readouterr().out

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "^a", "z[/x]", "--yes"])
    with pytest.raises(SystemExit):
        main()
    assert "z[/x][red]b.txt" in capsys.readouterr().out


def test_headless_no_matches(tmp_path, monkeypatch):
    """Headless mode should report and exit cleanly when nothing matches."""
    _make_files(tmp_path, ["baz.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "foo", "bar", "--yes"])

    main()

    assert sorted(os.listdir(tmp_path)) == ["baz.txt"]


@pytest.mark.parametrize(
    "pattern, replacement", [("(", "bar"), ("[", "bar"), ("foo", r"\9")]
)
def test_headless_invalid_regex(tmp_path, monkeypatch, capsys, pattern, replacement):
    """An invalid pattern or replacement should be reported and exit non-zero."""
    _make_files(tmp_path, ["foo.txt"])

    monkeypatch.setattr(
        "sys.argv", ["renux", str(tmp_path), pattern, replacement, "--yes"]
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    assert "Invalid pattern or replacement" in capsys.readouterr().out
    assert os.listdir(tmp_path) == ["foo.txt"]


def test_missing_directory(tmp_path, monkeypatch):
    """A missing directory should exit non-zero."""
    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path / "missing"), "a", "b"])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1


def test_headless_undo_reverts_last_rename(tmp_path, monkeypatch):
    """`--undo` should revert the last headless rename without opening the TUI."""
    _make_files(tmp_path, ["foo1.txt", "foo2.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "foo", "bar", "--yes"])
    main()
    assert sorted(os.listdir(tmp_path)) == ["bar1.txt", "bar2.txt"]

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "--undo"])
    main()
    assert sorted(os.listdir(tmp_path)) == ["foo1.txt", "foo2.txt"]


def test_headless_redo_reapplies_last_undo(tmp_path, monkeypatch):
    """`--redo` should reapply the last headless undo without opening the TUI."""
    _make_files(tmp_path, ["foo1.txt", "foo2.txt"])

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "foo", "bar", "--yes"])
    main()
    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "--undo"])
    main()
    assert sorted(os.listdir(tmp_path)) == ["foo1.txt", "foo2.txt"]

    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "--redo"])
    main()
    assert sorted(os.listdir(tmp_path)) == ["bar1.txt", "bar2.txt"]


def test_headless_undo_relative_path(tmp_path, monkeypatch):
    """Relative paths should share history with their absolute path only."""
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _make_files(first, ["foo.txt"])
    _make_files(second, ["bar.txt"])

    monkeypatch.chdir(first)
    monkeypatch.setattr("sys.argv", ["renux", ".", "foo", "bar", "--yes"])
    main()

    monkeypatch.chdir(second)
    monkeypatch.setattr("sys.argv", ["renux", ".", "--undo"])
    main()
    assert os.listdir(second) == ["bar.txt"]

    monkeypatch.setattr("sys.argv", ["renux", str(first), "--undo"])
    main()
    assert os.listdir(first) == ["foo.txt"]


def test_headless_undo_nothing_to_undo(tmp_path, monkeypatch, capsys):
    """`--undo` with an empty undo stack should report and not error."""
    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "--undo"])

    main()

    assert "Nothing to undo." in capsys.readouterr().out


def test_headless_redo_nothing_to_redo(tmp_path, monkeypatch, capsys):
    """`--redo` with an empty redo stack should report and not error."""
    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "--redo"])

    main()

    assert "Nothing to redo." in capsys.readouterr().out


def test_headless_exclude_skips_matching_files(tmp_path, monkeypatch):
    """`--exclude` should skip files matching an exact name or glob pattern."""
    _make_files(tmp_path, ["README.md", "Dockerfile", "foo1.txt", "foo2.txt"])

    monkeypatch.setattr(
        "sys.argv",
        [
            "renux",
            str(tmp_path),
            "foo",
            "bar",
            "--yes",
            "--exclude",
            "README.md",
            "--exclude",
            "Dockerfile",
        ],
    )

    main()

    assert sorted(os.listdir(tmp_path)) == [
        "Dockerfile",
        "README.md",
        "bar1.txt",
        "bar2.txt",
    ]


def test_headless_exclude_negation_reincludes_file(tmp_path, monkeypatch):
    """A `!`-prefixed exclude pattern should re-include a file matched by an
    earlier pattern, gitignore-style."""
    _make_files(tmp_path, ["foo1.txt", "foo2.txt", "foo3.txt"])

    monkeypatch.setattr(
        "sys.argv",
        [
            "renux",
            str(tmp_path),
            "foo",
            "bar",
            "--yes",
            "--exclude",
            "*.txt",
            "--exclude",
            "!foo1.txt",
        ],
    )

    main()

    assert sorted(os.listdir(tmp_path)) == ["bar1.txt", "foo2.txt", "foo3.txt"]
