import os

import pytest

from renux.backup import load_backup
from renux.cli import main
from renux.history import redo_last, undo_last


def test_undo_and_redo_move_batch(tmp_path):
    """Undo and redo should apply the batch and move it between stacks."""
    (tmp_path / "new.txt").touch()
    batch = [("old.txt", "new.txt")]
    undo_stack, redo_stack = [batch], []

    undo_last(str(tmp_path), undo_stack, redo_stack)
    assert os.listdir(tmp_path) == ["old.txt"]
    assert (undo_stack, redo_stack) == ([], [batch])

    redo_last(str(tmp_path), undo_stack, redo_stack)
    assert os.listdir(tmp_path) == ["new.txt"]
    assert (undo_stack, redo_stack) == ([batch], [])


def test_undo_skips_missing_files(tmp_path):
    """A file deleted since the rename should not block undoing the others."""
    (tmp_path / "new1.txt").touch()
    undo_stack = [[("old1.txt", "new1.txt"), ("old2.txt", "new2.txt")]]

    undo_last(str(tmp_path), undo_stack, [])

    assert os.listdir(tmp_path) == ["old1.txt"]


def test_undo_drops_batch_with_no_files_left(tmp_path):
    """A batch that can never be undone should not block older ones."""
    undo_stack, redo_stack = [[("old.txt", "new.txt")]], []

    with pytest.raises(ValueError, match="no longer exist"):
        undo_last(str(tmp_path), undo_stack, redo_stack)

    assert (undo_stack, redo_stack) == ([], [])


def test_failed_undo_keeps_batch(tmp_path):
    """A failed undo should stay in the history so it can be retried."""
    (tmp_path / "new.txt").touch()
    batch = [("gone/old.txt", "new.txt")]
    undo_stack, redo_stack = [batch], []

    with pytest.raises(ValueError, match="Could not rename"):
        undo_last(str(tmp_path), undo_stack, redo_stack)

    assert (undo_stack, redo_stack) == ([batch], [])


def test_headless_failed_rename(tmp_path, monkeypatch, capsys):
    """A failed rename should exit non-zero and not be added to the history."""
    (tmp_path / "a.txt").touch()
    monkeypatch.setattr("sys.argv", ["renux", str(tmp_path), "a", "no/such", "--yes"])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    assert "Could not rename" in capsys.readouterr().out
    assert load_backup(str(tmp_path)) == ([], [])
