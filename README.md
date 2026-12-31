# Claude Monitor for Lapis One

A live HUD for the PamirAI Lapis One's built-in 400x240 display. It shows your
Claude Code sessions, which ones need you, and how much of your plan is left.

![Claude Monitor showing four sessions, one waiting for approval](docs/screenshot.png)

## Features

- **Sessions:** every open session, plus those closed within the last hour.
  Sessions waiting for you come first.
- **Remote sessions (optional):** sessions on other computers with Remote
  Control on, and cloud sessions.
- **Plan usage:** the 5-hour session limit and the weekly limits, each with its
  reset time.
- **LED alerts:** the color tells you whether to look at the screen.
- **Themes:** eight looks to choose from on the device.
- **Updates:** new releases are downloaded for you, and open when you accept.
- **No dependencies:** only Python, PyGObject and FreeType, which ship with the
  device image.

The screen is available in English and Spanish, and you can
[add more languages](#languages).

## Requirements

- A Lapis One with `lapis-hwserviced` running, and a user in the
  `lapis-display-client` group. The default `lapis` user already is.
- Claude Code installed and signed in with a claude.ai subscription. Developed
  against version 2.1.358.

## Installation

The service file expects the project in `~/git/lapis-claude-monitor`. If yours is
elsewhere, edit `WorkingDirectory` in `claude-monitor.service` first.

```sh
git clone https://github.com/nikolmedo/lapis-claude-monitor ~/git/lapis-claude-monitor
cd ~/git/lapis-claude-monitor
mkdir -p ~/.config/systemd/user
cp claude-monitor.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now claude-monitor
```

Run these from a normal terminal, **not from inside a Claude Code session**.
Otherwise the CLI may refuse to list remote sessions.

`enable` starts the monitor at boot. For that to work without logging in, the
user needs lingering, which `loginctl enable-linger` turns on.

## Usage

```sh
systemctl --user start claude-monitor             # open
systemctl --user stop claude-monitor              # close
systemctl --user restart claude-monitor           # apply code changes
journalctl --user -u claude-monitor -f            # follow the log
python3 -m claude_monitor --snapshot frame.png    # preview without the display
```

| Option | Effect |
|---|---|
| `--remote` | Include remote and cloud sessions. On in the service file. |
| `--light` | Black on white instead of white on black. |
| `--lang CODE` | Language to use until you choose one in the settings, such as `en` or `es`. With `--snapshot`, it always applies. |
| `--theme NAME` | Theme to use until you choose one in the settings: `tech`, `clean`, `terminal`, `retro`, `focus`, `aquarium`, `airport` or `cassette`. With `--snapshot`, it always applies. |
| `--no-led` | Leave the LED alone. |
| `--no-update` | Run this copy of the code and never look for updates. Use it for development. |
| `--version` | Print the version and exit. |
| `--snapshot PNG` | Save one frame of local sessions and usage, then exit. |

### Themes

Click the fingerprint sensor to open the settings, swipe down to **Theme** and swipe left
or right, or press A, to change it. It applies at once and is kept for the next start.

| Tech | Clean |
|---|---|
| ![Tech theme](docs/screenshot.png) | ![Clean theme](docs/theme-clean.png) |
| **Terminal** | **Retro** |
| ![Terminal theme](docs/theme-terminal.png) | ![Retro theme](docs/theme-retro.png) |
| **Focus** | **Aquarium** |
| ![Focus theme](docs/theme-focus.png) | ![Aquarium theme](docs/theme-aquarium.png) |
| **Airport** | **Cassette** |
| ![Airport theme](docs/theme-airport.png) | ![Cassette theme](docs/theme-cassette.png) |

- **Tech** is the default: a HUD with the plan usage in a ring.
- **Clean** has plain type and one row per session.
- **Terminal** shows the most sessions, eight at a time.
- **Retro** has the windows of an early black and white computer.
- **Focus** shows one session in large type, to read from afar. Swipe to see the others.
- **Aquarium** makes each session a fish: it swims while the agent works, calls you when it
  needs you and sleeps when it is done. The seaweed grows with the plan usage.
- **Airport** is a departures board, whose flaps turn on the sessions that are working.
- **Cassette** winds its tape from one reel to the other as the session limit is used.

### Updates

The monitor looks for a new [release](https://github.com/nikolmedo/lapis-claude-monitor/releases)
when it starts and then once a day, while it is on screen. It downloads the new version,
verifies it and asks whether to restart:

- **A** opens the new version.
- **A click** leaves it for later. It asks again at the next daily check. The new version
  also opens the next time the monitor starts for any other reason.

To check at any time, open the settings, go to **Updates** and press A.

Versions are kept in `~/.local/share/claude-monitor/versions`, so your git checkout is
never modified. The service starts from the checkout and moves on to the newest version
there. A version that fails to start three times is skipped. To go back to the checkout,
add `--no-update` to `ExecStart` in the service file, then reload and restart it.

### Languages

Click the fingerprint sensor to open the settings. On **Language**, swipe left or right,
or press A, to change it. It applies at once and is kept in
`~/.config/claude-monitor/settings.json`.

With **Automatic**, the initial choice, the monitor uses `--lang` if given, then the
system language (`LANG`), and English if it has no file for it.

To add a language:

1. Copy `claude_monitor/languages/en.toml` to `<code>.toml`, such as `fr.toml` or
   `pt_BR.toml`, and translate the values. Keep the `{placeholders}`.
2. Run the tests. They check that nothing is missing and that every text fits.
3. Preview it with `python3 -m claude_monitor --lang fr --snapshot frame.png`.

A missing or invalid text shows in English, and the log says which one. The pixel
font covers the Latin alphabet with common accents, but not other scripts.

### Controls

| Input | Action |
|---|---|
| Swipe up or down on the fingerprint sensor | Scroll the session list. In the settings, move the selection |
| Swipe left or right | In the settings, change the selected value |
| Click the fingerprint sensor | Open or close the settings. Leave an update for later |
| A | Refresh plan usage. In the settings, change the value or check for updates. Accept an update |
| B | Open the system app switcher |

### Session states

| Label on screen | Meaning |
|---|---|
| `APPROVE` | Waiting for you to approve something |
| `ANSWER`, `WAITING` | Waiting for an answer, or for you in general |
| `WORKING` | Working on a turn |
| `DONE` | Turn finished, session still open |
| `FAILED` | Failed |
| `NEW` | Open, with no messages yet |
| `CLOSED` | Closed, or remote and offline |

In the Tech theme, the ring around the session usage spins only while at least one
agent is working. Every other theme has its own sign of that: the line below the
headline, the blinking cursor, the clock, the waves, the plane or the reels.

### LED

Local and remote sessions count together. The first match wins:

| Priority | Situation | LED |
|---|---|---|
| 1 | A session is waiting for you | Blinking orange |
| 2 | An agent is working | Blue |
| 3 | Nothing is running | Green |

## Where the data comes from

| Data | Source | Refresh |
|---|---|---|
| Open local sessions | `claude agents --json --all` | On change, or every 15 s |
| Recently closed sessions | Transcripts in `~/.claude/projects` | Same as above |
| Remote sessions | The CLI's `list_cloud_sessions` query | 10 s, or 30 s after a failure |
| Plan usage | `claude -p "/usage"` | 5 min |
| Updates | The latest release, from the GitHub API | At start, then daily |

None of these calls a model, so monitoring uses no tokens. The monitor never
reads your credentials: the CLI uses its own sign-in.

## Limitations

- **The LED works only while the monitor is on screen.** The system lends the
  LED to the app on display. Behind another app, the monitor pauses and cannot
  alert you.
- **Two sources are undocumented.** The `/usage` text and `list_cloud_sessions`
  may change in any Claude Code release.
- **Remote permission requests are not verified yet.** The state is inferred
  from the service's status words, and none has been observed waiting so far.
- **Remote changes can take 10 to 15 seconds to appear.**

## Troubleshooting

| Symptom | What to do |
|---|---|
| `NO REM` on screen | The remote query failed. The log has the reason. If it mentions a Claude Code session, restart the service from a normal terminal. |
| A remote session shows the wrong state | Look for `remote:` in the log. It lists each state with the original status words. |
| `UNAVAILABLE` instead of the usage | Usage could not be read. Run `claude -p "/usage"` to see why. |
| `Failed, try again` in the settings | The update failed. Look for `updates:` in the log. |
| `NO DATA` or `NO CONNECTION` | `claude agents --json --all` is failing. Run it by hand. |

## Development

```sh
python3 -m unittest discover -s tests -t .
```

To publish a version, run the **Release** workflow from the repository's Actions tab, or:

```sh
gh workflow run release.yml -f version=patch      # or minor, major
```

It runs the tests, raises the version of the last release, and publishes the package that
monitors install. The release's tag is the only place that holds the version: there is no
file to edit. A git checkout takes its version from the last tag it includes.

See [AGENTS.md](AGENTS.md) for the architecture and the project's rules.

## License

[MIT](LICENSE). This is an unofficial project, not affiliated with or endorsed by
Anthropic or PamirAI.
