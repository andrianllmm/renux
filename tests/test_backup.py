from renux.backup import load_backup, save_backup


def test_backup_is_stored_in_state_dir(tmp_path, state_dir):
    """History should round-trip through the user's state directory."""
    undo_stack = [[["a.txt", "b.txt"]]]

    save_backup(str(tmp_path), undo_stack, [])

    assert len(list((state_dir / "history").iterdir())) == 1
    assert load_backup(str(tmp_path)) == (undo_stack, [])
