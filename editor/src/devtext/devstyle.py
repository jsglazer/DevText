"""Read a DevStyle profile, and put its colours and the user's own into the stylesheets.

A profile is CSS with tokens such as ``--ds-accent``. Stylesheets use them as ``$ds-accent``. A terminal has no
transparency, so see-through colours are mixed with the background they sit on.

Textual gives every stylesheet its own variables, so a variable in the user's file can't reach the default rules.
``compose`` therefore fills in all variables before Textual reads the files.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from textual.color import Color, ColorParseError

# DevText's own colours, for when there is no profile. A stylesheet can set each by name.
PALETTE = {
    "page": "#282a35",
    "page-dark": "#181a24",
    "line": "#30323e",
    "rule": "#3d3f49",
    "text-body": "#b1b1b2",
    "text-bright": "#f8f8f3",
    "text-muted": "#a9a9ae",
    "text-dim": "#6b6c73",
    "blue": "#99a1bf",
    "lavender": "#ceb8f6",
    "lavender-page": "#3a3f55",
    "peach": "#f8d2a4",
    "green": "#63b16b",
    "purple": "#574b76",
    "cyan": "#8fd0d6",
    "red": "#ff8f8f",
}

# The palette colour that stands in for each DevStyle token without a profile. With one, setting a palette colour
# in the user's stylesheet still changes these tokens.
_TOKENS = {
    "bg": "page",
    "panel": "page",
    "raised": "page",
    "border": "rule",
    "overlay": "page-dark",
    "fg": "text-bright",
    "muted": "text-muted",
    "fg-on-accent": "page",
    "accent": "lavender",
    "accent-soft": "lavender-page",
    "focus-ring": "lavender",
    "link": "lavender",
    "error": "red",
    "warning": "peach",
    "success": "green",
    "info": "cyan",
    "editor-bg": "page",
    "editor-fg": "text-body",
    "gutter-bg": "page",
    "gutter-fg": "text-dim",
    "cursor": "text-bright",
    "selection": "purple",
    "active-line": "line",
    "matching-bracket": "purple",
    "selection-match": "purple",
    "search-match": "purple",
    "search-current": "peach",
    "broken": "red",
    "pair-highlight": "purple",
    "sync": "peach",
    "syn-heading": "peach",
    "syn-heading-1": "peach",
    "syn-heading-2": "peach",
    "syn-heading-3": "peach",
    "syn-heading-4": "peach",
    "syn-heading-5": "peach",
    "syn-heading-6": "blue",
    "syn-keyword": "lavender",
    "syn-env": "cyan",
    "syn-math": "green",
    "syn-number": "peach",
    "syn-atom": "peach",
    "syn-comment": "text-dim",
    "syn-code": "lavender",
    "syn-quote": "blue",
    "syn-link": "lavender",
    "syn-bracket": "text-muted",
    "syn-meta": "blue",
    "syn-error": "red",
    "page-bg": "page",
    "path": "text-muted",
}

# Colours that DevStyle has no token for: the palette colour, and the token to use with a profile.
_ROLES = {
    "dt-text": ("text-body", "fg"),
    "dt-bold": ("text-bright", "editor-fg"),
    "dt-italic": ("blue", "editor-fg"),
    "dt-url": ("blue", "muted"),
    "dt-list-marker": ("peach", "accent"),
    "dt-line-number": ("peach", "accent"),
    "dt-title": ("peach", "accent"),
    "dt-item": ("line", "raised"),
    "dt-hint": ("blue", "muted"),
    "dt-faint": ("text-dim", "muted"),
    "dt-problem": ("peach", "error"),
    "dt-focus": ("peach", "accent"),
    "dt-command-bar": ("page-dark", "bg"),
    "dt-shade": ("page-dark", "bg"),
    "dt-track": ("page-dark", "panel"),
    "dt-thumb": ("purple", "gutter-fg"),
}

# Backgrounds that carry text. ``$on-<name>`` is the text colour that is easiest to read there.
_BACKGROUNDS = (
    "ds-broken",
    "ds-cursor",
    "ds-matching-bracket",
    "ds-search-current",
    "ds-search-match",
    "ds-selection",
    "ds-warning",
    "dt-focus",
)

# These sit on the editor's page; the other colours sit on the window's.
_ON_PAGE = re.compile(
    r"editor-|gutter-|syn-|cursor|selection|active-line|matching-|search-|broken|pair-highlight|sync"
)
_REQUIRED = {"bg", "fg", "editor-bg", "editor-fg"}

_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_TOKEN = re.compile(r"--ds-([a-z0-9-]+)\s*:\s*([^;{}]+);")
_HEX = re.compile(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", re.IGNORECASE)
_NUMBER = r"\s*(\d+(?:\.\d+)?|\.\d+)\s*"
_RGB = re.compile(rf"rgba?\({_NUMBER},{_NUMBER},{_NUMBER}(?:,{_NUMBER})?\)", re.IGNORECASE)

# The parts of a stylesheet that matter for variables: comments and strings, which stay as they are,
# declarations such as ``$name: value;`` and references such as ``$name``.
_VARIABLES = re.compile(
    r"""(?P<skip>/\*.*?(?:\*/|\Z)|\#[ ][^\n]*|"[^"\n]*")
    |\$(?P<name>[\w-]+):(?P<value>(?:/\*.*?\*/|[^;\n{}])*);?
    |\$(?P<reference>[\w-]+)""",
    re.DOTALL | re.VERBOSE,
)
_REFERENCE = re.compile(r"\$([\w-]+)")

# SHA-256 of the default stylesheets of DevText 1.0.0 to 1.0.6. "Edit Styles" used to copy the whole file.
_OLD_DEFAULTS = {
    "eae119bb0657011d2736bc455bce5005ab380efcd5b0fff49f1d6c85d328fea8",
    "c3ff7822d952897a8cafcc0f0bd63456ba40f6e708e9698027b70f1e925c0a1e",
    "563c092bfa61157def9276122ab6f32a9d233315e472d253e71bc9103306055b",
    "1cc00d2f8791dfc57e8bba7aac89ba80acca69262f74508e72b869a3921a4699",
    "31d6f8bc518ec8a464a5bacc7024247d3337f83999a84929a01c39b17bfa57c4",
}


@dataclass(frozen=True)
class Profile:
    dark: bool
    # Every colour token as #rrggbb.
    colors: dict[str, str]


def read_profile(css: str) -> Profile | None:
    """Read a profile. Returns None if the text isn't a complete one."""
    own = _parse(css)
    if not own.keys() >= _REQUIRED or not _COMMENT.sub("", css).rstrip().endswith("}"):
        return None
    dark = "appearance=light" not in css.partition("*/")[0]
    default = Path(__file__).with_name(f"default-{'dark' if dark else 'light'}.css")
    if "muted" in own:
        # Profiles from before DevStyle 1.0.8 have no path colour.
        own.setdefault("path", own["muted"])
    colors = {**_parse(default.read_text(encoding="utf-8")), **own}
    page = colors["editor-bg"] = _over(colors["editor-bg"], colors["bg"])
    return Profile(
        dark,
        {
            name: _over(color, page if _ON_PAGE.match(name) else colors["bg"]).hex6.lower()
            for name, color in colors.items()
        },
    )


def _parse(css: str) -> dict[str, Color]:
    """The colour tokens. Other tokens and anything unreadable are left out."""
    colors = {name: _color(value.strip()) for name, value in _TOKEN.findall(_COMMENT.sub("", css))}
    return {name: color for name, color in colors.items() if color}


def _color(value: str) -> Color | None:
    if _HEX.fullmatch(value):
        return Color.parse(value)
    if match := _RGB.fullmatch(value):
        red, green, blue = (min(255, round(float(part))) for part in match.groups()[:3])
        return Color(red, green, blue, min(1.0, float(match[4])) if match[4] else 1.0)
    return None


def _over(color: Color, below: Color) -> Color:
    mixed = (
        round(part * color.a + base * (1 - color.a)) for part, base in zip(color.rgb, below.rgb, strict=True)
    )
    return Color(*mixed)


def is_old_default(css: str) -> bool:
    """Whether a user's stylesheet is an unedited copy of the defaults of an earlier version."""
    return _digest(css) in _OLD_DEFAULTS


def _digest(css: str) -> str:
    return hashlib.sha256(css.replace("\r\n", "\n").strip().encode()).hexdigest()


def compose(default: str, user: str, profile: Profile | None) -> tuple[str, str]:
    """Fill in the variables of the default stylesheet and the user's. Line numbers stay the same."""
    colors = _variables(profile, _declarations(user))
    return _fill(default, colors), _fill(user, colors)


def _declarations(css: str) -> dict[str, str]:
    return {
        match["name"]: _COMMENT.sub("", match["value"]).strip()
        for match in _VARIABLES.finditer(css)
        if match["name"]
    }


def _variables(profile: Profile | None, own: dict[str, str]) -> dict[str, str]:
    """The value of every variable. ``own`` has the ones that the user's stylesheet sets."""
    tokens = profile.colors if profile else {name: PALETTE[color] for name, color in _TOKENS.items()}
    known = PALETTE | {f"ds-{name}": color for name, color in tokens.items()}
    known |= {
        name: known[f"ds-{token}"] if profile else PALETTE[color] for name, (color, token) in _ROLES.items()
    }

    def expand(name: str, seen: frozenset[str]) -> str:
        def value(match: re.Match[str]) -> str:
            other = match[1]
            if other in own and other not in seen:
                return expand(other, seen | {other})
            # Leave Textual's own variables to Textual.
            return known.get(other, match[0])

        return _REFERENCE.sub(value, own[name])

    changed = {name: expand(name, frozenset({name})) for name in own}
    values = known | changed
    for name, color in _TOKENS.items():
        if color in changed and f"ds-{name}" not in changed:
            values[f"ds-{name}"] = changed[color]
    for name, (color, token) in _ROLES.items():
        if name not in changed:
            if color in changed:
                values[name] = changed[color]
            elif profile:
                values[name] = values[f"ds-{token}"]
    for name in _BACKGROUNDS:
        values.setdefault(
            "on-" + name[3:], _readable_on(values[name], values["ds-fg"], values["ds-editor-bg"])
        )
    return values


def _readable_on(background: str, *choices: str) -> str:
    try:
        below = _luminance(Color.parse(background))
        return max(choices, key=lambda choice: _contrast(_luminance(Color.parse(choice)), below))
    except ColorParseError:
        return choices[0]


def _luminance(color: Color) -> float:
    red, green, blue = (
        part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in color.normalized
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one: float, other: float) -> float:
    return (max(one, other) + 0.05) / (min(one, other) + 0.05)


def _fill(css: str, values: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        if match["skip"] is not None:
            return match[0]
        if match["name"]:
            return "\n" * match[0].count("\n")
        return values.get(match["reference"], match[0])

    return _VARIABLES.sub(replace, css)
