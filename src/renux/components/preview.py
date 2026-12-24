from typing import TYPE_CHECKING

from rich.text import Text
from textual.widget import Widget
from textual.widgets import Tree

from renux.renamer import get_renames

if TYPE_CHECKING:
    from renux.app import RenameApp


class Preview(Widget):
    """Tree widget for live preview of renaming changes."""

    app: "RenameApp"

    def compose(self):
        tree = Tree(Text(self.app.directory), id="preview-tree")
        yield tree

    def on_mount(self) -> None:
        self._tree: Tree = self.query_one("#preview-tree", Tree)
        self._tree.root.expand()
        self.update_preview()

    def update_preview(self) -> None:
        # Get files and their renaming results

        try:
            renames = get_renames(
                self.app.files,
                self.app.directory,
                self.app.pattern,
                self.app.replacement,
                self.app.options,
            )
        except ValueError:
            renames = []  # The pattern is likely still being typed

        theme = self.app.current_theme
        self._tree.root.remove_children()
        for old, new in renames:
            disabled = old in self.app.disabled_files or self.app.is_excluded(old)
            text = Text()
            text.append(
                "▢ " if disabled else "▣ ", "dim" if disabled else theme.primary
            )
            text.append(old, "dim" if disabled else theme.foreground)
            if old != new:
                text.append(" → ", "dim bold")
                text.append(new, ("dim" if disabled else theme.primary) + " bold")

            self._tree.root.add_leaf(text, data=old)

    def on_tree_node_selected(self, event: Tree.NodeSelected) -> None:
        if event.node is None or event.node.data is None:
            return
        file_name: str = event.node.data
        if file_name in self.app.disabled_files:
            self.app.disabled_files.remove(file_name)
        else:
            self.app.disabled_files.append(file_name)
        self.update_preview()
