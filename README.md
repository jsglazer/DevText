# DevText

[![GitHub release](https://img.shields.io/github/v/release/jsglazer/DevText?logo=github)](https://github.com/jsglazer/DevText/releases) [![License](https://img.shields.io/badge/License-MIT-blue.svg)](https://github.com/jsglazer/DevText/blob/main/LICENSE) [![Made with Claude](https://img.shields.io/badge/Made_with-Claude-D97756?logo=anthropic)](https://claude.ai) [![CI](https://github.com/jsglazer/DevText/actions/workflows/ci.yml/badge.svg)](https://github.com/jsglazer/DevText/actions/workflows/ci.yml) [![CodeQL](https://github.com/jsglazer/DevText/actions/workflows/codeql.yml/badge.svg)](https://github.com/jsglazer/DevText/actions/workflows/codeql.yml) [![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/jsglazer/DevText/badge)](https://securityscorecards.dev/viewer/?uri=github.com/jsglazer/DevText)

A writing app for Markdown with two modes, insert and navigate. It recognises Markdown and colours it, but never renders or hides it: you always see the text you typed.

DevText is a [Textual](https://textual.textualize.io) editor inside a small native Mac window. The app carries its own Python, so it needs no terminal and nothing else installed. The same editor also runs in any terminal.

## Installing

DevText needs macOS 14 or later on a Mac with Apple silicon.

1. Download `DevText-<version>.dmg` from the [latest release](https://github.com/jsglazer/DevText/releases/latest).
2. Open it and drag DevText to Applications.

The app is notarized by Apple, so it opens without a warning.

## Updating

DevText doesn't check for updates itself. Your version is at the right end of the status bar; compare it with the [latest release](https://github.com/jsglazer/DevText/releases/latest). To update:

1. Save your work and quit DevText (`⌘Q`).
2. Download the new `.dmg` from the latest release and open it.
3. Drag DevText to Applications and choose **Replace**.

Your styles and options are in `~/.config/devtext`, outside the app, so they are kept. Your own stylesheet still loads on top of the style profile. A `devtext` command linked as described under [Command line](#command-line) updates with the app.

If you build from source instead, run `git pull` and then `make app`, quit DevText, and replace the copy in Applications with `build/DevText.app`.

## Modes

DevText opens in navigate mode. Press `i` to type and `esc` to go back; no other key starts typing. Press `m` for a list of every command. The status bar shows the mode on the left and DevText's version on the right.

Below it, the command bar shows the last command you ran and when, such as `12-21 12:19:31 Down: 5j`.

| Navigate key | Does |
|---|---|
| `h` `j` `k` `l` | Left, down, up, right. `j` and `k` move by screen row, so they walk through wrapped paragraphs |
| `w` `b` `e` | Next word, previous word, end of word |
| `0` `^` `$` | Start of line, first character, end of line |
| `{` `}` | Previous and next paragraph |
| `gg` `G` | Top and bottom of the document; `12G` goes to line 12 |
| `ctrl+d` `ctrl+u` | Half a page down and up |
| `f` or `/`, then `n` `N` | Search, next match, previous match |
| `i` | Insert text at the cursor |
| `s` | Save |
| `o` | Open a file, in a new tab in the app or in place of the current one in a terminal |
| `m` | List all commands |
| `u` `ctrl+r` | Undo and redo |

A number before a movement repeats it: `5j`, `3w`.

In insert mode the Mac's usual control keys work: `ctrl+f` `ctrl+b` `ctrl+n` `ctrl+p` move right, left, down and up, `ctrl+a` `ctrl+e` go to the start and end of the line, `ctrl+d` `ctrl+h` delete a character, and `ctrl+k` deletes to the end of the line.

## Shortcuts in either mode

| Key | Mac menu | Does |
|---|---|---|
| `⌘←` `⌘→` | `⌘←` `⌘→` | Start and end of the line; in a wrapped paragraph, of the screen row |
| `⌘↑` `⌘↓` | `⌘↑` `⌘↓` | Top and bottom of the document |
| `⇧⌘←` `⇧⌘→` | `⇧⌘←` `⇧⌘→` | Select to the start or end of the line |
| `⇧⌘↑` `⇧⌘↓` | `⇧⌘↑` `⇧⌘↓` | Select to the top or bottom of the document |
| `⌃⌥↑` `⌃⌥↓` | `⌃⌥↑` `⌃⌥↓` | Move the current line, or all the lines the selection touches, up or down |
| `⌃Space` | | Start a selection, described below |
| `⌥S` | `⌘S` | Save |
| `F12` | `⇧⌘S` | Save as |
| `⌥O` | `⌘O` | Open |
| `⇧⌥R` | `⇧⌘R` | Read the file from disk again; it asks first if you have unsaved changes |
| `⌥F` | `⌘F` | Search |
| `⌥T` | `⌘T` | Go to the outline; move with `j` `k`, jump with `enter` |
| `⌥R` | `⌘R` | Go to the recent files; move with `j` `k`, open with `enter` |
| `⌃Tab` | `⌃Tab` | Switch the top of the sidebar between the outline and the recent files; DevText remembers the choice |
| `⌥Tab` | | Move through the sidebar: outline or recent files, search, results. `⇧⌥Tab` goes back, `esc` returns to the text |
| `⌥B` | `⌘B` | Show or hide the sidebar |
| `⌥L` | `⌘L` | Show or hide line numbers; DevText remembers the choice |
| `⌥W` | `⌃⌘W` | Wrap long lines, or let them run off the side; DevText remembers the choice |
| `⌥P` | `⇧⌘P` | Command palette |
| `⌥Q` | `⌘Q` | Quit |

Double-click to select a word, and triple-click to select the paragraph: the lines around it up to the nearest blank ones.

`⌃Space` starts a selection at the cursor, and every movement then extends it, including searches. `⌘C` copies it and `esc` cancels it. In navigate mode the character under the cursor is part of the selection; press `i` to type over it, cut it or delete it. If you have several keyboard layouts, macOS may use `⌃Space` to switch between them; you can turn that off in **System Settings > Keyboard > Keyboard Shortcuts > Input Sources**.

In a terminal, the Option shortcuts need Option to act as Alt or Meta. `⌥F`, `⌥B`, `⌥Tab` and `⌃Tab` also need a terminal with the kitty keyboard protocol, such as Ghostty, kitty or iTerm2; others send the same codes for word movement and Shift-Tab. The `⌘` arrows, and `⌘B` for the sidebar, work only in terminals that pass `⌘` on.

## Search

Press `f` or `/` and type. `↓` and `↑` move through the results while you are still in the search box, and `enter` puts the cursor on the current one. After that, `n` and `N` go to the next and previous match. Search ignores case unless you type a capital letter.

## Files

DevText opens any text file saved as UTF-8, whatever its extension: `.txt`, `.md`, `.json`, `.vs`, source code and so on. The title bar shows the file's full path.

Markdown and `.txt` files get Markdown colours. Code is coloured by language, which DevText recognises from the file name or a `#!` first line: CSS, JSON, shell, Python, Swift, R, Stata, LaTeX and [many more](https://pygments.org/languages/). Files over 500,000 characters are not coloured as code.

If another program changes the open file, DevText shows the new version within a second and keeps your place. With unsaved changes it leaves your text alone and tells you.

The last 20 files you opened or saved are in **File > Open Recent**, in the sidebar (`⌥R`) and in the command palette. In the app they open in a new tab; in a terminal they replace the current file.

## Brackets

With the cursor on a `(`, `[` or `{`, or its closing partner, both are highlighted. When you type, the bracket just before the cursor counts too.

A bracket without a partner has a red background. In code, brackets inside strings and comments are ignored. In Markdown, a pair has to be in the same paragraph, and list markers such as `1)`, inline code and math are left alone.

## Tabs and windows

In the app, every document opens in a tab of the front window. `⇧⌘[` and `⇧⌘]` go to the previous and next tab, and `⌘W` closes one. The name of the open tab has a coloured background, based on the accent colour of the style profile. To give a tab its own window, choose **View > Move Tab to New Window**, or right-click the tab. That window can have tabs of its own. **Window > Merge All Windows** puts everything back together.

When you start the app without choosing a file, it opens the document you last saved.

## Styles

DevText takes its colours from the shared [DevStyle](https://github.com/jsglazer/devstyle) profile. Choose one in **View > Style Profile**; open documents change straight away. While **Follow Shared Style** is ticked in that menu, your choice also applies to the other apps that share the style. Untick it to give DevText a profile of its own. The font and text size are separate, in **View > Font** and the items below it.

The Mac app saves the profile it is showing to `~/.config/devtext/theme.css`, and again when the profile or the Mac's light or dark appearance changes. The editor in a terminal reads that file, so it has the colours the app last showed, and an open session follows changes while the app is running. Without a usable `theme.css`, DevText uses its own dark colours.

### Your own styles

Choose **DevText > Edit Styles…** (or run `devtext --styles`) to open `~/.config/devtext/devtext.tcss`, which starts as a short file of examples. It is applied on top of the profile, so write only what you want to change:

```css
$peach: #ffb86c;                               /* one of DevText's palette colours, wherever it is used */
$ds-editor-bg: #1b1d26;                        /* one colour of the profile, here --ds-editor-bg */
.editor--h1 { color: $green; text-style: bold; }  /* one part of the editor */
```

Saving restyles every open document. If the file has a mistake, DevText says so and keeps the last good styles. Delete it to go back to the profile.

The language is [Textual CSS](https://textual.textualize.io/guide/CSS/), which can set colour, background, bold, italic, underline and strike. All the default rules are in [`devtext.tcss`](editor/src/devtext/devtext.tcss), and the palette colours are in [`devstyle.py`](editor/src/devtext/devstyle.py).

Up to version 1.0.6, Edit Styles made a full copy of the defaults. If you never edited yours, DevText now ignores it. If you did, it still sets every colour and hides the profile; keep only the lines you changed.

## Command line

The app contains the terminal version. Link it to use it as `devtext note.md`:

```sh
ln -s /Applications/DevText.app/Contents/Resources/editor/devtext /usr/local/bin/devtext
```

## Building

Needs macOS 14 or later, Xcode, [uv](https://docs.astral.sh/uv/) and, for `make lint`, SwiftLint.

```sh
make app     # build/DevText.app, signed with the identity in $SIGNING_IDENTITY
make check   # tests and lint
```

- `editor/` is the Python editor. `markdown.py`, `syntax.py`, `brackets.py`, `motions.py`, `search.py`, `files.py` and `devstyle.py` are plain logic with no user interface.
- `Sources/DevText/` is the Mac window, built on [SwiftTerm](https://github.com/migueldeicaza/SwiftTerm). `Sources/DevTextCore/` holds its testable logic.
- The version number is set in `editor/src/devtext/__init__.py`.

## License

MIT
