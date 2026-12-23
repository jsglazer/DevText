"""Tests for the style profile and the user's stylesheet."""

import subprocess
from pathlib import Path

import pytest

import devtext
from devtext import devstyle
from devtext.app import DEFAULT_STYLES, STARTER_STYLES, DevTextApp

PACKAGE = Path(devtext.__file__).parent
DARK = (PACKAGE / "default-dark.css").read_text()
LIGHT = (PACKAGE / "default-light.css").read_text()
SAMPLE = "# Title\n\n**bold** and *slanted* text\n"
OWN_PAGE, OWN_HEADING = "#282a35", "#f8d2a4"


@pytest.fixture
def make(tmp_path):
    def build(theme=None, styles=None, text=SAMPLE):
        (tmp_path / "note.md").write_text(text)
        if theme is not None:
            (tmp_path / "theme.css").write_text(theme)
        if styles is not None:
            (tmp_path / "user.tcss").write_text(styles)
        return DevTextApp(tmp_path / "note.md", user_styles=tmp_path / "user.tcss")

    return build


def page(app):
    return app.editor.styles.background.hex6.lower()


def heading(app):
    return app.editor.get_line(0).spans[-1].style.color.triplet.hex


def token(css, name):
    return devstyle.read_profile(css).colors[name]


def old_defaults():
    log = ["git", "log", "--format=%H", "b71cf9c", "--", "src/devtext/devtext.tcss"]
    folder = PACKAGE.parent.parent
    try:
        commits = subprocess.run(log, cwd=folder, capture_output=True, text=True, check=True).stdout.split()
        return [
            subprocess.run(
                ["git", "show", f"{commit}:./src/devtext/devtext.tcss"],
                cwd=folder,
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for commit in commits
        ]
    except (OSError, subprocess.CalledProcessError):
        return []


@pytest.mark.parametrize("css", [DARK, LIGHT])
async def test_profile_colours_the_editor(make, css):
    app = make(css)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert page(app) == token(css, "editor-bg")
        assert heading(app) == token(css, "syn-heading-1")
        assert app.current_theme.dark is (css is DARK)


async def test_profile_changes_while_open(make):
    app = make()
    async with app.run_test() as pilot:
        await pilot.pause()
        assert (page(app), heading(app)) == (OWN_PAGE, OWN_HEADING)
        for css in (DARK, LIGHT, DARK.replace("#ef6b63", "#abcdef")):
            app.theme_path.write_text(css)
            app.check_styles()
            await pilot.pause()
            assert page(app) == token(css, "editor-bg")
            assert heading(app) == token(css, "syn-heading-1")
        app.theme_path.unlink()
        app.check_styles()
        await pilot.pause()
        assert (page(app), heading(app)) == (OWN_PAGE, OWN_HEADING)
        assert app.theme == "textual-dark"


@pytest.mark.parametrize("css", ["", "nonsense }", DARK[: len(DARK) // 2], ":root { --ds-bg: #000000; }"])
async def test_damaged_profile_keeps_own_colours(make, css):
    app = make(css)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert (page(app), heading(app)) == (OWN_PAGE, OWN_HEADING)


async def test_profile_that_is_not_text_keeps_own_colours(make):
    app = make()
    app.theme_path.write_bytes(b"\xff\xfe\x00")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert page(app) == OWN_PAGE


@pytest.mark.parametrize("theme", [None, DARK, LIGHT])
async def test_one_palette_line(make, theme):
    app = make(theme, "$peach: #112233;")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert heading(app) == "#112233"
        assert page(app) == (token(theme, "editor-bg") if theme else OWN_PAGE)


async def test_one_profile_colour(make):
    app = make(DARK, "$ds-editor-bg: #102030")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert page(app) == "#102030"
        assert heading(app) == token(DARK, "syn-heading-1")


async def test_one_rule_can_use_any_colour(make):
    app = make(DARK, ".editor--h1 { color: $cyan; }")
    async with app.run_test() as pilot:
        await pilot.pause()
        assert heading(app) == devstyle.PALETTE["cyan"]
        assert page(app) == token(DARK, "editor-bg")


async def test_old_unedited_copy_does_not_hide_the_profile(make):
    copies = old_defaults()
    if not copies:
        pytest.skip("needs the git history")
    assert all(devstyle.is_old_default(css) for css in copies)
    app = make(DARK, copies[0])
    async with app.run_test() as pilot:
        await pilot.pause()
        assert heading(app) == token(DARK, "syn-heading-1")
        # Once it is edited, it counts.
        app.user_styles.write_text(copies[0].replace("#f8d2a4", "#112233"))
        app.check_styles()
        await pilot.pause()
        assert heading(app) == "#112233"
        assert page(app) == OWN_PAGE


@pytest.mark.parametrize(
    "mistake", [".editor--h1 { color: nonsense", "$peach: nonsense;", "$peach: $peach2;"]
)
async def test_mistake_keeps_the_profile(make, mistake):
    app = make(DARK, mistake)
    async with app.run_test() as pilot:
        await pilot.pause()
        assert heading(app) == token(DARK, "syn-heading-1")
        assert len(app._notifications) == 1
        # A new profile still applies, without the same message again.
        app.theme_path.write_text(LIGHT)
        app.check_styles()
        await pilot.pause()
        assert heading(app) == token(LIGHT, "syn-heading-1")
        assert len(app._notifications) == 1


async def test_mistake_keeps_the_last_good_styles_with_a_new_profile(make):
    app = make(DARK, "$peach: #112233;")
    async with app.run_test() as pilot:
        await pilot.pause()
        app.user_styles.write_text("$peach: ;.x {")
        app.check_styles()
        app.theme_path.write_text(LIGHT)
        app.check_styles()
        await pilot.pause()
        assert heading(app) == "#112233"
        assert page(app) == token(LIGHT, "editor-bg")


async def test_edit_styles_starts_with_a_file_that_changes_nothing(make):
    app = make(DARK)
    async with app.run_test() as pilot:
        app.action_edit_styles()
        await pilot.pause()
        assert app.user_styles.read_text() == STARTER_STYLES.read_text()
        app.check_styles()
        assert page(app) == token(DARK, "editor-bg")
        assert not app._notifications


async def test_starter_examples_work(make):
    examples = STARTER_STYLES.read_text().replace("/* $", "$").replace("/* .", ".").replace("; */", ";")
    app = make(DARK, examples.replace("} */", "}"))
    async with app.run_test() as pilot:
        await pilot.pause()
        assert not app._notifications
        assert page(app) == "#1b1d26"


def test_see_through_colours_are_mixed():
    css = DARK.replace(
        "--ds-selection: rgba(143, 155, 255, 0.28)", "--ds-selection: rgba(255, 255, 255, 0.5)"
    )
    css = css.replace("--ds-editor-bg: " + _raw(DARK, "editor-bg"), "--ds-editor-bg: #000000")
    assert token(css, "selection") == "#808080"


def _raw(css, name):
    return dict(devstyle._TOKEN.findall(css))[name]


def test_missing_token_comes_from_the_default_of_the_same_appearance():
    css = LIGHT.replace(f"--ds-accent: {_raw(LIGHT, 'accent')};", "")
    assert token(css, "accent") == _raw(LIGHT, "accent")


def test_every_token_has_a_palette_colour():
    assert devstyle.read_profile(DARK).colors.keys() == devstyle._TOKENS.keys()


def test_compose_keeps_lines_comments_and_textual_variables():
    user = "/* $peach: red; */\n$mine: $peach\n;\n.a { color: $mine; background: $primary; }"
    default, own = devstyle.compose("$x: 1;\n.b { color: $peach; }", user, None)
    assert default == "\n.b { color: #f8d2a4; }"
    assert own.startswith("/* $peach: red; */\n")
    assert "color: #f8d2a4; background: $primary;" in own


def test_palette_colours_can_refer_to_each_other():
    _, own = devstyle.compose("", "$a: $b; $b: $a; $peach: $green; .x { color: $peach; }", None)
    assert "color: #63b16b" in own


def test_default_styles_use_only_known_variables():
    default, _ = devstyle.compose(DEFAULT_STYLES.read_text(), "", None)
    assert "$" not in devstyle._COMMENT.sub("", default)


@pytest.mark.parametrize("name", sorted(path.name for path in PACKAGE.glob("default-*.css")))
def test_text_is_readable_on_its_background(name):
    values = devstyle._variables(devstyle.read_profile((PACKAGE / name).read_text()), {})
    for background in devstyle._BACKGROUNDS:
        text, below = (
            devstyle._luminance(devstyle.Color.parse(values[key]))
            for key in ("on-" + background[3:], background)
        )
        assert devstyle._contrast(text, below) >= 4, background
    kinds = ["ds-syn-math", "ds-syn-env", "ds-syn-meta", "ds-syn-keyword", "ds-syn-number"]
    assert len({values[kind] for kind in kinds}) == len(kinds)
