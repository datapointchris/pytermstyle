"""House terminal style for the Python CLIs: palette, section header, help grammar.

Counterpart to ``gotermstyle`` for the Go CLIs and ``formatting.sh`` for the bash
ones. The three render the same house style, so tools written in different
languages are indistinguishable side by side on PATH.

Names are re-exported flat, because that is how every call site spells them::

    from pytermstyle import bold, cyan, help_header, help_row

``formatting.__all__`` declares which names those are. The module itself stays
reachable as ``from pytermstyle import formatting`` for tests, which reset the
help grammar's module-level state between screens. See ``formatting`` for the
two deliberate constraints: one help screen per process, and a palette resolved
once at import.
"""

from pytermstyle import formatting
from pytermstyle.formatting import *  # noqa: F403

__all__ = formatting.__all__
