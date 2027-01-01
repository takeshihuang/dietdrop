# DietDrop

English · **[繁體中文](README.md)**

**Drop files and videos in. Spend fewer AI tokens.**

Videos, recordings, documents and web pages all go into one window, and DietDrop turns them into Markdown on your own Mac. Then tell Claude or Codex to take a look. Your AI reads the key points by itself and opens a section only when it needs the detail. No copy and paste, and no swallowing the full text.

Inside lives the **Markdown Creature**. Bulky files go in, slim Markdown comes out. (The diet is for your tokens. This is not a food app.)

![DietDrop eats a file, chews it and hands a slim version to the AI](docs/images/demo-en.gif)

## Download

Get the `.dmg` from **[Releases](https://github.com/takeshihuang/dietdrop/releases/latest)**.

You need macOS 13 or later on a Mac with Apple silicon (M1 or newer).

1. Open the `.dmg` and drag DietDrop to Applications.
2. The first time you open it, macOS says it cannot verify the developer, because the app has no paid Apple developer signature. Press Done, go to System Settings → Privacy & Security, scroll down and press Open Anyway.
3. Press Set everything up. It checks your memory and disk space and installs only what your Mac can run. You never need Terminal, and nothing has to be installed first.
4. Press Connect AI, then Connect, to link Claude Code, Codex, Claude Desktop or Cursor.

To pick items yourself, open Choose myself:

| Item | What it is for | Approximate size |
|---|---|---|
| Basics (required) | Documents, web pages, videos with subtitles | 0.7 GB |
| Text recognition | Scanned PDFs, text in images | 0.1 GB |
| Speech to text | Recordings, videos without subtitles | 2.6 GB |
| Ollama and a local model | Section summaries made on your Mac | 0.8 GB, plus a model from 3.4 GB |

### How good does my Mac need to be?

**Converting to Markdown does not need a local model.** It works on every supported Mac. A local model only writes section summaries in advance. Without one, your AI starts from the outline and an opening excerpt.

| Memory | Local model |
|---|---|
| 8 GB | `gemma3:4b` runs but slows your Mac; skipping it is fine |
| 16 GB | `gemma3:4b` runs well |
| 24 GB or more | `gemma3:12b` runs well |
| 48 GB or more | `gemma3:27b` runs well |

These are estimates from model size and memory. Models smaller than 4b are not offered because their summaries are not good enough. Only Ollama is supported for now.

## How to use it

1. Drag files or folders to the monster, click its mouth to choose files, or paste a link.
2. Tell your AI: "Analyze the latest one in DietDrop."

Your AI reads over [MCP](https://modelcontextprotocol.io). It can only read the output folder. It cannot change anything or reach your other files. When you press Connect, DietDrop adds only its own entry to that tool's settings. Config files it edits directly (Claude Desktop, Cursor) are backed up first.

If your AI does not support MCP, press Copy overview on a finished item and paste it.

## What you can drop in

| Input | What happens |
|---|---|
| PDF, Word, Excel, PowerPoint, EPUB, HTML, CSV, plain text | Converted with Microsoft MarkItDown |
| Scanned PDF | Text is recognized page by page, up to 100 pages |
| Video links from YouTube, Vimeo, Bilibili and others | Subtitles first; audio is transcribed only if there are none |
| Video and audio files | Transcribed on your Mac, with timestamps |
| Web pages | The text is fetched |
| Folders | Each file is processed, up to 200 |

What it cannot convert: files with a password or copy protection, content behind a sign-in, images without text, and videos without speech. Handwriting and blurry scans may be misread.

## Good to know

- **Send images straight to your AI.** Converting them does not save tokens, and it loses the picture, colors and layout. The app reminds you when you drop one in. Convert only if you just want the text.
- **Savings depend on the content.** Long documents and videos save a lot. A one-page file saves almost nothing. Token counts in the app are estimates, not billing figures.
- **Local summaries can be wrong.** They help the AI find the right section. Check the section before quoting.
- **Pages and videos behind a sign-in do not work.**
- **Before downloading a video**, make sure the site's terms and your local law allow it.
- **Where your data goes:** conversion, recognition, transcription and summaries all run on your Mac. The network is used to fetch links you paste, to download tools, and when your own AI reads the content.
- **Web pages and documents can hide instructions aimed at AI.** The MCP server tells the AI to treat content as data, but that is not a guarantee. Be careful with sources you do not trust.

## Uninstall

Move the app to the Trash and delete `~/Library/Application Support/DietDrop`. Converted content is in `~/Documents/DietDrop`; keep it or delete it. Remove Ollama and its models separately.

## Languages

The interface comes in 繁體中文, 简体中文, English, 日本語 and 한국어. To add one, copy and translate [`src/locales/en.json`](src/locales/en.json), add a line to [`src/i18n.ts`](src/i18n.ts), and send a pull request.

## Development

```
UI src/ ──▶ Rust src-tauri/ ──subprocess──▶ Python dietdrop/
AI tools ──MCP (stdio)──▶ dietdrop/mcp_server.py
```

You need Node.js, Rust and Python 3.11 or later. The tests also need `yt-dlp` and `ffmpeg`.

```bash
npm install
python3 -m pip install 'markitdown[all]' pytest
python3 -m pytest tests
npm run tauri dev
npm run tauri build
```

## License

[MIT](LICENSE). Other software it uses is listed in [THIRD_PARTY.md](THIRD_PARTY.md).
