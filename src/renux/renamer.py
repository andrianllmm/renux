import os
import re
import uuid

from renux.constants import DEFAULT_OPTIONS
from renux.tags import FILTERS, PLACEHOLDERS, PlaceholderContext


def _placeholder_pattern(*, stateful: bool) -> re.Pattern:
    """Regex matching `{name}`, `{name(args)}`, or `{name(args)|filter...}`
    for placeholders with the given statefulness."""
    names = [p.name for p in PLACEHOLDERS.values() if p.stateful == stateful]
    if not names:
        return re.compile(r"(?!)")  # never matches
    alternation = "|".join(re.escape(name) for name in names)
    return re.compile(rf"\{{({alternation})(?:\((.*?)\))?((?:\|[^{{}}]+)*)\}}")


def apply_filters(value: str, filter_chain: str) -> str:
    """Apply a `|filter1|filter2` chain to `value`, skipping unknown filter names."""
    for name in filter_chain.split("|"):
        if not name:
            continue
        filt = FILTERS.get(name)
        if filt:
            value = filt.func(value)
    return value


def _check_targets_free(directory: str, renames: list[tuple[str, str]]) -> None:
    """Raise if a new name belongs to an existing file outside of `renames`."""
    sources = {old for old, _ in renames}
    for old, new in renames:
        new_path = os.path.join(directory, new)
        if new in sources or not os.path.lexists(new_path):
            continue
        # On case-insensitive filesystems, `a.txt` -> `A.txt` finds itself
        if old.casefold() == new.casefold() and os.path.samefile(
            os.path.join(directory, old), new_path
        ):
            continue
        raise ValueError(f"`{new}` already exists. Try again.")


def check_renames(directory: str, renames: list[tuple[str, str]]) -> None:
    """Raise if `renames` can't be applied without losing files."""
    # Abort if no files need renaming
    if sum(1 for f in renames if f[0] != f[1]) <= 0:
        raise ValueError("No files to rename. Try again.")

    # Check for potential duplicate file names
    seen = set()
    for _, new_name in renames:
        if new_name in seen:
            raise ValueError("There will be duplicate files. Try again.")
        seen.add(new_name)

    _check_targets_free(directory, renames)


def apply_renames(directory: str, renames: list[tuple[str, str]]) -> None:
    """Apply the renaming changes. If one fails, revert the others and raise."""
    check_renames(directory, renames)

    done: list[tuple[str, str]] = []
    for old_name, new_name in _order_renames(renames):
        try:
            os.rename(
                os.path.join(directory, old_name), os.path.join(directory, new_name)
            )
        except OSError as e:
            message = f"Could not rename `{old_name}` to `{new_name}`: {e.strerror}."
            stuck = _roll_back(directory, done)
            if stuck:
                message += f" Could not restore: {', '.join(stuck)}."
            raise ValueError(message) from e
        done.append((old_name, new_name))


def _order_renames(renames: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Order renames so that no file is overwritten before it is renamed.

    Unchanged files are skipped. New names must be unique."""
    pending = {old: new for old, new in renames if old != new}
    steps: list[tuple[str, str]] = []
    for start in list(pending):
        # Follow a -> b -> c, then rename from the end
        chain: list[tuple[str, str]] = []
        name = start
        while name in pending:
            new_name = pending.pop(name)
            chain.append((name, new_name))
            name = new_name

        if chain and name == start:
            # A cycle has no free end, so move the first file out of the way
            temp_name = f".renux-{uuid.uuid4().hex}"
            steps.append((start, temp_name))
            chain[0] = (temp_name, chain[0][1])

        steps.extend(reversed(chain))
    return steps


def _roll_back(directory: str, done: list[tuple[str, str]]) -> list[str]:
    """Revert completed renames, returning the names that could not be restored."""
    stuck = []
    for old_name, new_name in reversed(done):
        try:
            os.rename(
                os.path.join(directory, new_name), os.path.join(directory, old_name)
            )
        except OSError:
            stuck.append(new_name)
    return stuck


def get_renames(
    files: list[str],
    directory: str,
    pattern: str,
    replacement: str,
    options: dict,
) -> list[tuple[str, str]]:
    """Rename multiple files in a directory based on specified search and replacement criteria."""
    # Initialize counters for stateful placeholders (e.g. {counter(...)})
    counters = []
    for match in _placeholder_pattern(stateful=True).finditer(replacement):
        name, args = match.group(1), match.group(2) or ""
        placeholder = PLACEHOLDERS[name]
        initial = placeholder.initial(args) if placeholder.initial else 1
        counters.append(initial)

    # Store the original and new name of each file
    renames: list[tuple[str, str]] = []
    for file_name in files:
        try:
            new_name = get_rename(
                file_name,
                directory,
                pattern,
                replacement,
                options,
                counters,
            )
        except re.error as e:
            raise ValueError(f"Invalid pattern or replacement: {e}.") from e
        except Exception:
            continue
        renames.append((file_name, new_name))

    return renames


def _sub(pattern: str, repl: str, string: str, count: int, flags: int) -> str:
    """Like `re.sub`, but skips a zero-length match immediately adjacent to the
    previous match (e.g. avoids `.*` matching the whole string and then
    matching again at the empty end)."""
    pieces = []
    pos = 0
    last_end = -1
    n_subs = 0
    for m in re.finditer(pattern, string, flags):
        if count and n_subs >= count:
            break
        start, end = m.span()
        if start < pos or (start == end and start == last_end):
            continue
        pieces.append(string[pos:start])
        pieces.append(m.expand(repl))
        pos = end
        last_end = end
        n_subs += 1
    pieces.append(string[pos:])
    return "".join(pieces)


def get_rename(
    file_name: str,
    directory: str,
    pattern: str,
    replacement: str,
    options: dict,
    counters: list[int] | None = None,
) -> str:
    """Generate a new file name by applying the search pattern and replacement rules."""
    options = {**DEFAULT_OPTIONS, **options}  # options overrides DEFAULT_OPTIONS

    # Abort if no search pattern is given (avoids matching/replacing every character)
    if not pattern:
        return file_name

    flags = 0

    if not options["regex"]:
        pattern = re.escape(pattern)

    if not options["case_sensitive"]:
        flags |= re.IGNORECASE

    # Only the part being renamed counts as a match
    name, ext = os.path.splitext(file_name)
    target = {"name": name, "ext": ext[1:]}.get(options["apply_to"], file_name)

    # Abort if no match is found for the pattern
    if not re.search(pattern, target, flags):
        return file_name

    # Process placeholders in the replacement string
    replacement = process_counter_placeholder(replacement, counters or [])
    replacement = process_date_placeholders(replacement, file_name, directory)

    # Apply renaming based on the target (file name, extension, or both)
    new_name = _sub(pattern, replacement, target, options["count"], flags=flags)
    if options["apply_to"] == "name":
        new_name += ext
    elif options["apply_to"] == "ext":
        new_name = f"{name}.{new_name}"

    # Apply additional text operations
    new_name = apply_text_operations(new_name)

    return new_name


def process_counter_placeholder(replacement: str, counters: list[int]) -> str:
    """Replace stateful placeholders (e.g. {counter(...)}) in the replacement string."""
    pattern = _placeholder_pattern(stateful=True)
    index = 0

    def replace(match: re.Match) -> str:
        nonlocal index
        name, args, filter_chain = (
            match.group(1),
            match.group(2) or "",
            match.group(3) or "",
        )
        placeholder = PLACEHOLDERS[name]

        current = counters[index]
        ctx = PlaceholderContext(args=args, counter=current, file_name="", directory="")
        result = placeholder.resolve(ctx)

        counters[index] = (
            placeholder.advance(args, current) if placeholder.advance else current
        )
        index += 1

        return apply_filters(result, filter_chain)

    return pattern.sub(replace, replacement)


def process_date_placeholders(replacement: str, file_name: str, directory: str) -> str:
    """Replace non-stateful placeholders (e.g. {now}, {created_at}) with resolved values."""
    pattern = _placeholder_pattern(stateful=False)

    def replace(match: re.Match) -> str:
        name, args, filter_chain = (
            match.group(1),
            match.group(2) or "",
            match.group(3) or "",
        )
        placeholder = PLACEHOLDERS[name]
        ctx = PlaceholderContext(
            args=args, counter=None, file_name=file_name, directory=directory
        )
        result = placeholder.resolve(ctx)
        return apply_filters(result, filter_chain)

    return pattern.sub(replace, replacement)


def apply_text_operations(text: str) -> str:
    """Apply text transformations using tag syntax like {<group>|<filter>}."""
    # Pattern to match tag syntax like {<group>|<filter1>|<filter2>...}
    tag_pattern = re.compile(r"\{([^{}|]+)((?:\|[^{}|]+)+)\}")

    def transform_match(match: re.Match) -> str:
        group = match.group(1)  # The group reference (e.g., \1)
        filter_chain = match.group(2)  # The filter(s) to apply (e.g., |slugify)

        return apply_filters(group, filter_chain)

    # Replace all transformations in the text
    return tag_pattern.sub(transform_match, text)
