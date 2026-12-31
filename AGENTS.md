# AGENTS.md

Guidance for coding agents working on this repository. See
[README.md](README.md) for what the app does and how to use it.

## Commands

```sh
python3 -m unittest discover -s tests -t .        # run all tests
python3 -m unittest tests.test_ui                 # run one module
python3 -m claude_monitor --no-update             # run this code, not a newer release
python3 -m claude_monitor --snapshot /tmp/f.png   # render real local data to a PNG
journalctl --user -u claude-monitor -n 30         # read the service log
```

There is no build step, linter or package to install.

## Layout

| File | Responsibility |
|---|---|
| `claude_monitor/__main__.py` | Arguments, main loop, input handling, LED colors |
| `claude_monitor/sources.py` | Sessions, remote sessions, usage, polling threads (`Feed`) |
| `claude_monitor/themes/` | Layout and animation, one module per theme. `common.py` is shared |
| `claude_monitor/ui.py` | The settings screen and the question about updates |
| `claude_monitor/settings.py` | Settings saved on the device, and their screen's state |
| `claude_monitor/updates.py` | Finds, installs and starts new releases |
| `claude_monitor/i18n.py` | Loads and checks on-screen text; picks the language |
| `claude_monitor/languages/*.toml` | On-screen text, one file per language |
| `claude_monitor/hud.py` | Drawing blocks: pixel font, digits, rings, plates |
| `claude_monitor/draw.py` | 1-bit canvas, FreeType bindings, PNG output |
| `claude_monitor/window.py` | `lapis-hwserviced` app-window protocol client |
| `claude_monitor/led.py` | LED grants through `LedControl` |
| `tools/bump.py` | Works out the next version, for the Release workflow |
| `.github/workflows/` | Tests, and the release package |

Data flows one way: `Feed` polls, `compose()` draws the static scene when the
content changes, `animate()` (both in the theme) adds motion per frame, and `Window.submit()` sends it.

## Rules

- **English only** in code, comments, log messages, tests and documentation. The
  exception is the translations in `languages/`.
- **No on-screen text in the code.** Add each text to `en.toml`, the reference, and to
  every other language. `tests/test_i18n.py` checks that they match and fit.
- **No new dependencies.** The device has no pip, Pillow, numpy or cairo. Use the
  standard library, `gi.repository.Gio`/`GLib` and FreeType through `ctypes`.
- **Never read `~/.claude/.credentials.json`** or call the Claude API directly.
  Go through the `claude` CLI.
- **Do not call a model to collect data.** Monitoring must not use tokens.
- **Keep private data out of the repository.** Use made-up session titles and
  projects in tests and screenshots.

## Behavior to preserve

- LED and headline priority, over local and remote sessions together: waiting for
  the user, then working, then nothing running. No data yet means LED off.
- In every theme, the sign that agents are working (in Tech, the usage ring and the
  header trail) moves only while at least one agent is
  working, even if its card is scrolled out of view. A waiting card still blinks.
- When a remote status is unclear, prefer a false alert over a missed permission
  request (`_WAITING_WORD` in `sources.py`).
- A failing source must never stop the monitor. Show the problem and keep going.
- Never restart into a new version without the user accepting it, and never let the
  question hide the headline or the first cards.
- Poll and draw only while the window is on display.

## Pitfalls

**Remote sessions.** The CLI refuses `list_cloud_sessions` when the caller was
started from inside a Claude Code session. This is deliberate. Do not bypass it
by clearing environment variables or by relaunching through systemd. Ask the user
to restart the service from their own terminal, then read the log.

**CLI queries.** They run with `~/.cache/claude-monitor` as their working
directory, which is how the monitor filters them out of its own list. Let the
process exit by closing its stdin: killing it leaves an orphan file in
`~/.claude/sessions`.

**Undocumented formats.** `/usage` output, `list_cloud_sessions` rows, transcripts
and `~/.claude/sessions` can change between CLI releases. Parse them tolerantly
and cover changes with tests.

**Display.**
- The frame is 400x240, 1 bit per pixel. Keep a 4-pixel margin and draw nothing
  below y = 214, where the system toolbar sits.
- Send a frame only after the daemon requests one.
- A click of the fingerprint sensor can also arrive as a swipe or a tap. `Controls`
  ignores swipes right after a click, and nothing uses the tap.
- Answer every input with a frame. The daemon stops delivering inputs after four
  without a reply.
- The protocol reference is in `/usr/share/lapis-hwserviced/app-window/`.

**LED.** A grant exists only while the window is on display, starts shortly after
the first presented frame, and must be renewed. The direct `Led` interface is not
for apps.

**Updates.** The service starts the checkout, which replaces itself with the newest
version in `~/.local/share/claude-monitor/versions` (`updates.launch`). Older versions
therefore start newer ones: keep accepting every existing command-line option, keep
`--version` printing only the number, and keep the package's name and layout
(`claude-monitor-X.Y.Z.tar.gz`). A checkout older than the installed version does not run
your changes: use `--no-update`. The version is the release's
tag: the Release workflow writes it to `claude_monitor/VERSION` in the package, and a
checkout asks git. Never commit that file.

**Animation.** `CYCLE` frames are cached per scene, so every motion must repeat
within `CYCLE` frames.

**Themes.** `themes/__init__.py` says what a module needs. Leave the headline and the first
session above y = 121, where the question about updates starts. `tests/test_ui.py` checks
motion and margins for every theme.

## Before finishing a change

1. Run the tests.
2. For visual changes, render a snapshot and look at it. Check every
   theme and language, long titles, an empty list, more than four sessions, and the error states.
3. Tell the user to restart the service. The running one keeps the old code.
4. Update `README.md` if options, states or data sources changed.
