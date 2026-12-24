import os

from renux.renamer import apply_renames

Renames = list[tuple[str, str]]


def undo_last(
    directory: str, undo_stack: list[Renames], redo_stack: list[Renames]
) -> None:
    """Revert the last batch and move it to `redo_stack`."""
    renames = [(new, old) for old, new in undo_stack[-1]]
    _replay(directory, renames, undo_stack, redo_stack)


def redo_last(
    directory: str, undo_stack: list[Renames], redo_stack: list[Renames]
) -> None:
    """Reapply the last undone batch and move it to `undo_stack`."""
    _replay(directory, redo_stack[-1], redo_stack, undo_stack)


def _replay(
    directory: str, renames: Renames, source: list[Renames], target: list[Renames]
) -> None:
    """Apply `renames`, then move the last batch of `source` to `target`.

    Files that no longer exist are skipped. If applying fails, the batch stays
    in `source` so it can be retried."""
    present = [
        (old, new)
        for old, new in renames
        if os.path.lexists(os.path.join(directory, old))
    ]
    if all(old == new for old, new in present):
        # Can never succeed, so drop it instead of blocking older batches
        source.pop()
        raise ValueError("The renamed files no longer exist.")

    apply_renames(directory, present)
    target.append(source.pop())
