# DevText

A writing app for Markdown with two modes, insert and navigate. It recognises Markdown and colours it, but never renders or hides it: you always see the text you typed.

DevText is a [Textual](https://textual.textualize.io) editor inside a small native Mac window. The app carries its own Python, so it needs no terminal and nothing else installed. The same editor also runs in any terminal.

## Modes

DevText opens in navigate mode. Press `i` to type and `esc` to go back. The bottom left corner shows the mode.

| Navigate key | Does |
|---|---|
| `h` `j` `k` `l` | Left, down, up, right. `j` and `k` move by screen row, so they walk through wrapped paragraphs |
| `w` `b` `e` | Next word, previous word, end of word |
| `0` `^` `$` | Start of line, first character, end of line |
| `{` `}` | Previous and next paragraph |
| `gg` `G` | Top and bottom of the document; `12G` goes to line 12 |
| `ctrl+d` `ctrl+u` | Half a page down and up |
| `/` then `n` `N` | Search, next match, previous match |
| `i` `a` `o` | Insert here, after the cursor, or on a new line below |
| `u` `ctrl+r` | Undo and redo |

A number before a movement repeats it: `5j`, `3w`.

## Shortcuts in either mode

| In the app | In a terminal | Does |
|---|---|---|
| `⌘S` | `ctrl+s` | Save |
| `⇧⌘S` | `f12` | Save as |
| `⌘F` | `ctrl+f` | Search |
| `⌘T` | `ctrl+t` | Go to the outline; move with `j` `k`, jump with `enter` |
| `⌃⌘S` | `ctrl+b` | Show or hide the sidebar |
| `⇧⌘P` | `ctrl+p` | Command palette |

Search ignores case unless you type a capital letter.

## Styles

Every colour and text style is in one CSS file, [`devtext.tcss`](editor/src/devtext/devtext.tcss). Choose **DevText > Edit Styles…** (or run `devtext --styles`) to open your own copy at `~/.config/devtext/devtext.tcss`. Saving it restyles every open window. If the file has a mistake, DevText says so and keeps the last good styles. Delete it to go back to the defaults.

The file uses [Textual CSS](https://textual.textualize.io/guide/CSS/), which can set colour, background, bold, italic, underline and strike. Font and text size are in the **View** menu.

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

- `editor/` is the Python editor. `markdown.py`, `motions.py`, `search.py` and `files.py` are plain logic with no user interface.
- `Sources/DevText/` is the Mac window, built on [SwiftTerm](https://github.com/migueldeicaza/SwiftTerm). `Sources/DevTextCore/` holds its testable logic.
- The version number is set in `editor/src/devtext/__init__.py`.

## License

MIT
