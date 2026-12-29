"""Terminal rendering for the Python CLIs: color palette, section header, help grammar.

``formatting.sh``, a bash helper library, renders the same house style for bash
CLIs, and ``gotermstyle`` renders it for Go CLIs. This is the third rendering,
and the parallel is the point. Colors are raw ANSI so any consumer can import this
without pulling a dependency of its own, and the codes match what the other two
emit, so a Python screen and a bash screen sitting next to each other on PATH
are indistinguishable.

The help grammar mirrors ``formatting.sh`` function for function, so a
``show_help`` reads the same in either language::

    help_header('menu labs', 'Small experiments worth revisiting.')
    help_usage('menu labs <verb>')

    help_section('Commands')
    help_row('menu labs list', '', 'List every lab')
    help_row('menu labs show', '<id>', 'Show one lab')

    help_end()

``help_row`` buffers rather than printing, so the flush can size the description
column from the longest buffered row. No call site passes a width or a color.
Close a screen with ``help_end``, and use ``help_text`` rather than ``print`` for
prose between rows so pending rows flush ahead of it. Rows on either side of a
``help_text`` are therefore sized separately, even within one section.

There is deliberately no ``dim``. Faint text is unreadable on many terminal
themes, so emphasis is ``bold`` or a palette color.

Two constraints are deliberate, and are constraints rather than oversights.

**One help screen per process.** The grammar keeps its buffered rows and section
state in module-level globals, so two screens rendered concurrently in one
process would interleave. Every consumer is a one-shot CLI rendering a single
screen, which is what makes the globals affordable, and the alternative — a
``Screen`` object respelled at every call site — costs the grammar the prose-like
reading that is its whole appeal, and forks the API away from ``formatting.sh``.
Tests that render several screens call ``reset_help_state`` between them.

**The palette is resolved once, at import.** ``COLOR = color_enabled()`` runs on
import, so ``NO_COLOR`` set afterwards has no effect: set it, or ``FORCE_COLOR``,
*before* importing. The constants are consumed by direct f-string interpolation
(``print(f'{CYAN}{title}{RESET}')``) throughout every consumer, so blanking the
constants is the only gate that reaches those call sites without rewriting all of
them. It also keeps the padding arithmetic honest either way, since widths are
measured on the uncolored text already. The palette resolves to empty strings
when nothing will render them, so ``<tool> --help > notes.txt`` writes text
rather than escape sequences.
"""

import os
import shutil
import sys

# The package re-exports exactly these names flat. When this module never
# defines a listed name, importing the package fails.
__all__ = [
    'CYAN',
    'YELLOW',
    'GREEN',
    'RED',
    'BLUE',
    'MAGENTA',
    'WHITE',
    'COMMAND',
    'BOLD',
    'RESET',
    'BAR',
    'COLOR',
    'color_enabled',
    'paint',
    'cyan',
    'green',
    'yellow',
    'red',
    'blue',
    'magenta',
    'bold',
    'clip',
    'header',
    'help_header',
    'help_usage',
    'help_section',
    'help_row',
    'help_text',
    'help_end',
    'reset_help_state',
]


def color_enabled(stream=None) -> bool:
    """Whether escape sequences will be seen by anything that can render them.

    ``NO_COLOR`` is the user saying they do not want colour (no-color.org) and
    wins outright. ``FORCE_COLOR`` answers a different question — "is this a
    terminal" — for a caller that knows the detection is wrong: a CI log that
    renders escapes, a pager invoked with ``-R``, a test that needs the codes in
    order to assert on them. Preference beats detection, so NO_COLOR is checked
    first.
    """
    if os.environ.get('NO_COLOR'):
        return False
    if os.environ.get('FORCE_COLOR'):
        return True
    if os.environ.get('TERM') == 'dumb':
        return False
    stream = sys.stdout if stream is None else stream
    try:
        return stream.isatty()
    except (AttributeError, ValueError):  # not a stream, or already closed
        return False


COLOR = color_enabled()


def _code(sequence: str) -> str:
    return sequence if COLOR else ''


CYAN = _code('\033[0;96m')
YELLOW = _code('\033[0;93m')
GREEN = _code('\033[0;92m')
RED = _code('\033[0;91m')
BLUE = _code('\033[0;94m')
MAGENTA = _code('\033[0;95m')
WHITE = _code('\033[0;97m')
COMMAND = _code('\033[0;36m')
BOLD = _code('\033[1m')
RESET = _code('\033[0m')
# Matches the default width of formatting.sh's _separator, so a Python screen and
# a bash screen draw the same rule.
BAR = '━' * 50

# The roles that appear in nearly every CLI (commands, options, examples) get a
# fixed color, so they become learnable across tools. App-specific headings
# rotate through the rest of the palette by position, keeping adjacent sections
# distinct without any screen choosing.
#
# The examples title also sets its rows in the command color, in flush_rows.
EXAMPLES_SECTION = 'examples'
SECTION_COLORS = {
    'commands': CYAN,
    'verbs': CYAN,
    'suites': CYAN,
    'groups': CYAN,
    'phases': CYAN,
    'options': MAGENTA,
    'flags': MAGENTA,
    'arguments': MAGENTA,
    'environment variables': MAGENTA,
    EXAMPLES_SECTION: YELLOW,
}
SECTION_ROTATION = (GREEN, BLUE, WHITE)

pending_rows: list[tuple[str, str, str]] = []
section_title = ''
section_index = 0


def _write(line: str = '') -> None:
    """Write one line to stdout. Every line this module draws goes through here.

    ``sys.stdout`` is looked up on each call rather than bound at import, so a
    redirect or a test's capture installed after import still receives the
    screen.
    """
    sys.stdout.write(f'{line}\n')


def paint(color: str, text: str) -> str:
    return f'{color}{text}{RESET}'


def cyan(text: str) -> str:
    return paint(CYAN, text)


def green(text: str) -> str:
    return paint(GREEN, text)


def yellow(text: str) -> str:
    return paint(YELLOW, text)


def red(text: str) -> str:
    return paint(RED, text)


def blue(text: str) -> str:
    return paint(BLUE, text)


def magenta(text: str) -> str:
    return paint(MAGENTA, text)


def bold(text: str) -> str:
    return paint(BOLD, text)


def _boxed_title(text: str) -> None:
    """Draw the boxed title, a cyan bar, the text and a bar, that both headers share."""
    _write(f'{CYAN}{BAR}{RESET}')
    _write(f'{CYAN} {text}{RESET}')
    _write(f'{CYAN}{BAR}{RESET}')


def header(title: str) -> None:
    """Print a boxed section header (bar, title, bar, trailing blank line)."""
    _boxed_title(title)
    _write()


def clip(text: str, used: int) -> str:
    """``text`` shortened to fit the terminal alongside ``used`` other columns.

    Callers pass the uncolored surrounding text's length and color the result
    afterwards, so a clip can never land inside an escape sequence and leak a
    raw code onto the screen. Every character this family clips around (``↳``,
    ``·``, ``…``) is one column wide, so ``len`` is the display width.
    """
    room = shutil.get_terminal_size().columns - used
    if len(text) <= room or room < 2:
        return text
    return text[: room - 1] + '…'


def section_color(title: str, index: int = 0) -> str:
    return SECTION_COLORS.get(title.lower(), SECTION_ROTATION[index % len(SECTION_ROTATION)])


def help_header(name: str, tagline: str = '') -> None:
    """Open a help screen. Blank line leads, matching formatting.sh's print_header."""
    reset_help_state()
    _write()
    _boxed_title(name)
    if tagline:
        _write(tagline)


def help_usage(*lines: str) -> None:
    """Print usage lines. The ``Usage:`` label is ours, so every screen matches."""
    _write()
    prefix = 'Usage: '
    for line in lines:
        _write(f'{COMMAND}{prefix}{line}{RESET}')
        prefix = '       '


def help_section(title: str) -> None:
    global section_title, section_index
    flush_rows()
    section_title = title
    color = section_color(title, section_index)
    section_index += 1
    _write()
    _write(title)
    _write(f'{color}{"─" * (len(title) + 15)}{RESET}')


def help_row(name: str, args: str = '', description: str = '') -> None:
    pending_rows.append((name, args, description))


def help_text(*lines: str) -> None:
    flush_rows()
    for line in lines:
        _write(line)


def help_end() -> None:
    flush_rows()
    reset_help_state()
    _write()


def reset_help_state() -> None:
    """Discard any buffered rows and forget the current section.

    The one place that knows every piece of the grammar's state. ``help_header``
    and ``help_end`` call it, and so does a test that renders several screens in
    one process.
    """
    global section_title, section_index
    pending_rows.clear()
    section_title = ''
    section_index = 0


def flush_rows() -> None:
    """Print the buffered rows, sizing the column from the longest left side.

    The width is measured on the uncolored text and the color is applied after,
    because an f-string field width counts the escape bytes and would push every
    description right by the length of the escape.
    """
    if not pending_rows:
        return

    # An example is a command you would type, so it reads in the command color
    # rather than the name color used for a listing.
    color = COMMAND if section_title.lower() == EXAMPLES_SECTION else CYAN
    width = max(len(f'{name} {args}'.rstrip()) for name, args, _ in pending_rows) + 2

    for name, args, description in pending_rows:
        left = f'{name} {args}'.rstrip()
        pad = ' ' * max(width - len(left), 0)
        trailing = f' {args}' if args else ''
        # A continuation row carries no name, so it opens no color. RESET still
        # follows its empty name, which a terminal renders as nothing.
        row_color = color if name else ''
        _write(f'{row_color}  {name}{RESET}{trailing}{pad}{description}'.rstrip())

    pending_rows.clear()
