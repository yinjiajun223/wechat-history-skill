# wechat-history-skill

[中文](README.md) · [Release](https://github.com/yinjiajun223/wechat-history-skill/releases/latest) · [License](LICENSE) · [Credits](THIRD_PARTY_NOTICES.md)

Analyze one authorized WeChat conversation at a time. Personal noncommercial study only. This is source-available software, not an OSI open-source license. No affiliation with Tencent or WeChat.

## Install

Use Python 3.10+ on Windows, macOS or Linux. The core requires no third-party modules. Extract the release ZIP and place the wechat-history folder under ~/.agents/skills for Codex or ~/.claude/skills for Claude Code. Do not overwrite another skill.

### Install with npm / npx

With Node.js and npm installed, choose one command. Check for an existing skill first. The -y flag skips installer prompts and may overwrite files. Omit it for interactive confirmation.

```sh
# Codex
npx skills@1.12.1 add yinjiajun223/wechat-history-skill -g -a codex --skill wechat-history --copy -y

# Claude Code
npx skills@1.12.1 add yinjiajun223/wechat-history-skill -g -a claude-code --skill wechat-history --copy -y
```

npx runs [Vercel Skills](https://github.com/vercel-labs/skills) version 1.12.1 and copies the GitHub default branch into your personal skills directory. Python is still required. Live queries also require a separately configured CLI. Start a fresh session. For a pinned skill version, use the release ZIP or Git.

### Install with Git

Alternatively clone the tag:

```sh
git clone --depth 1 --branch v1.0.0 https://github.com/yinjiajun223/wechat-history-skill.git "$HOME/.agents/skills/wechat-history"
```

Start a fresh session and use `$wechat-history` or `/wechat-history`. In the installed folder run the synthetic demo, substituting python3 or py -3 where appropriate:

```sh
python -X utf8 scripts/history.py --doctor
python -X utf8 scripts/history.py --file examples/demo.json --chat 演示群 --since 2026-01-01 --until 2026-01-02 --report demo.html
```

Expect three records over two days. Open demo.html locally for sender, month and hour charts. The report includes the query scope and completeness warnings, while the command result includes the output path. Reports are aggregate only and are never overwritten. Remove just the installed skill directory to uninstall.

## Data sources

Use one UTF-8 CSV or JSON file per conversation. See [sample](examples/demo.json). An array of objects also works. Required fields are time (local YYYY-MM-DD HH:MM with optional seconds) and content. Optional fields are chat, sender and string sender_id. For live CLI responses, `messages_structured` takes precedence when present. Use --self-id only for a confirmed ID. Nickname labels may collide. Unknown authors remain unverified. Do not combine aliases across pages.

Alternatively omit --file to call a separately installed, trusted, authorized [TheRaptors-style CLI](https://github.com/TheRaptors/wechat-cli) via PATH. Check `wechat-cli history --help` for --format json, --start-time, --end-time, --limit and --offset. A current CLI that returns `messages_structured` supplies stable sender IDs. Legacy CLI output remains supported with unverified labels. Use an exact name or unique ID. The adapter targets the 0.2.6 source interface, not wx, and rejects shell wrappers on Windows. Detection checks presence only. This skill does not initialize accounts, access keys or bundle third-party software.

### Windows integration test

The v1.0.0 release package passed a read-only test in one authorized Windows WeChat environment with a separate installation of [TheRaptors/wechat-cli 0.2.6](https://github.com/TheRaptors/wechat-cli/tree/6770e1e0c0847e193fb3e3b22e4cd6b93de9aacc).

- CLI detection, private and group queries, multi-day filtering, keyword matching, pagination and empty results worked as expected.
- The skill generated an offline HTML report. Default output omitted message bodies, and the script rejected an excerpt request without explicit consent.
- An independent check of each sampled private message confirmed that its timestamp and sender attribution matched the local record. This cross-check was specific to the test. Display names alone cannot establish identity in normal use.

This manual test is separate from CI and covers only the Windows setup and versions above. Live WeChat queries on macOS and Linux and AI host integration remain untested.

Dates are inclusive. --limit defaults to 500, --offset skips recent rows. CLI filtering by --keyword occurs after pagination, while file filtering happens before pagination. A page can therefore return zero matching rows while a later page still has matches. In that case `warnings` includes `keyword_scoped_to_page`. If `more_pages` appears, continue with the returned `next_offset`. Treat `partial_data` as incomplete. File mode reads the whole file into memory. Check format, paths, date range, permissions or upstream setup on failure. The CLI times out after 120 seconds.

### Result metadata

The JSON result includes a `query` object with the chat, date range, keyword and pagination settings. `identity_mode` describes the available sender identity source. `stable_sender_count`, `label_sender_count` and `unknown_sender_count` count stable IDs, unverified display labels and missing senders. `self_id_provided` and `self_id_matched` describe whether the confirmed `--self-id` matched a stable sender ID. `next_offset` is the recommended offset for the next page.

`warnings` is an array of machine-readable codes. Common values are `unverified_sender_labels`, `unknown_senders`, `self_id_unmatched`, `keyword_scoped_to_page`, `partial_data` and `more_pages`. `labelN` values are local aliases for the current result page and cannot be joined across separate pages. A warning must be reflected in the user-facing summary before interpreting counts or claiming completeness.

When `--report` is supplied, the JSON result also includes `report_path`. Reports always use a new path and never overwrite an existing file.

Use `--show-senders` only when the user explicitly asks to see participant names. It displays names returned by the data source and adds a `sender_legend` with the corresponding sender IDs. Duplicate names and unverified labels still require confirmation. The default mode keeps anonymous aliases.

## Privacy and media

Default output is aggregated locally. The AI host may receive prompts, arguments and results. Only after explicit informed permission, append --consent --excerpts N (1–200000, latest matching records, 500 characters each) and repeated --mask terms. Set N to the quantity covered by the permission. Confirm again before expanding the date or quantity range. Redaction is imperfect. The flag declares consent, it cannot verify permission. Do not expose confidential text, logs or identifiers.

After separate media consent, `--media --consent` asks the external CLI for local attachment paths. The result may include `media_items`. Paths are never opened or uploaded automatically. `media.py` can decode legacy single-byte XOR WeChat `.dat` images. Newer V2 `.dat` files require an additional AES key, which the program never reads or guesses. Install Pillow for images, also opencv-python-headless for video, or faster-whisper with an existing local model for speech. Use `python scripts/media.py photo.dat --output preview.jpg --consent` or supply a video to sample four frames. Use `python scripts/media.py voice.wav --audio-model /path/to/local-model --consent` for a local transcript. Visual previews are not anonymized. Confirm separately before AI review. No automatic uploads, model downloads or chat sending.

Run `python -X utf8 -m unittest discover -s tests -v`. CI covers synthetic core tests and mocked CLI responses only. For rights concerns use [Issues](https://github.com/yinjiajun223/wechat-history-skill/issues) with public URLs and a description. Never post private data. Verified concerns will be addressed by correction, removal or other appropriate action.
