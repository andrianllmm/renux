import asyncio
from unittest.mock import MagicMock, patch

from textual.widgets import Label, Tree

from renux.app import RenameApp


@patch("renux.app.get_renames")
@patch("renux.app.apply_renames")
def test_action_save_success(mock_apply, mock_get):
    app = RenameApp(".", "foo", "bar", {})
    app.query_one = MagicMock()
    app.query_one.return_value = MagicMock()

    mock_get.return_value = [("file1.txt", "file2.txt")]

    app.action_save()

    mock_apply.assert_called_once()
    app.query_one.assert_called()


def test_action_save_failure_keeps_history(tmp_path):
    """A failed save should not add an entry to the undo history."""
    (tmp_path / "a.txt").touch()
    app = RenameApp(str(tmp_path), "no match", "b", {})
    app.query_one = MagicMock()

    app.action_save()

    assert app.undo_stack == []


def test_brackets_are_shown_literally(tmp_path):
    """Square brackets in messages and paths should not be treated as markup."""
    directory = tmp_path / "[red]dir"
    directory.mkdir()

    async def run() -> tuple[str, str]:
        app = RenameApp(str(directory))
        async with app.run_test() as pilot:
            app.show_message("`a[/foo]b.txt` already exists.")
            await pilot.pause()
            return (
                str(app.query_one("#message", Label).render()),
                str(app.query_one("#preview-tree", Tree).root.label),
            )

    message, root = asyncio.run(run())
    assert message == "`a[/foo]b.txt` already exists."
    assert root == str(directory)
