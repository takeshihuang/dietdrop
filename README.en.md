# DietDrop

English · **[繁體中文](README.md)**

**Drop files and videos in. Spend fewer AI tokens.**

Videos, recordings, documents and web pages all go into one window, and DietDrop turns them into Markdown on your own Mac. Then tell Claude or Codex to take a look. Your AI reads the key points by itself and opens a section only when it needs the detail. No copy and paste, and no swallowing the full text.

Inside lives the **Markdown Creature**. Bulky files go in, slim Markdown comes out. (The diet is for your tokens. This is not a food app.)

![DietDrop eats a file, chews it and hands a slim version to the AI](docs/images/demo-en.gif)

## Download

Get the `.dmg` from **[Releases](https://github.com/takeshihuang/dietdrop/releases/latest)**.

You need macOS 14 or later on a Mac with Apple silicon (M1 or newer). Intel Macs and Windows are not supported for now.

1. Open the `.dmg` and drag DietDrop to Applications.
2. The first time you open it, macOS says it cannot verify the developer, because the app has no paid Apple developer signature. Press Done, go to System Settings → Privacy & Security, scroll down and press Open Anyway.
3. Press Set everything up. It checks your memory and disk space and installs only what your Mac can run. You never need Terminal, and nothing has to be installed first.
4. Press Connect AI, then Connect, to link Claude Code, Codex, Claude Desktop, Cursor or Antigravity.

### Three things to do after installing

1. **Press Connect.** Once is enough, even after you update DietDrop.
2. **Quit your AI and open it again.** Switch to it and press ⌘Q. Closing the window is not enough: the AI will not see DietDrop and will look for your file elsewhere.
3. **Try one file.** When it is ready, press Ask AI. If the AI can tell you what is inside, it works.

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

These are estimates from model size and memory. Models smaller than 4b are not offered because their summaries are not good enough.

**Do I have to use Ollama?** No. Set everything up installs Ollama because it is the easiest route. If you already use [LM Studio](https://lmstudio.ai), turn on its local server (default port 1234, context length 8192 or more) and DietDrop uses the models you have instead of installing Ollama. Converting works without either.

## Connect your AI

Once connected, your AI reads what DietDrop converted by itself, with no copy and paste. The technology behind it is called MCP. You do not need to understand it, just do this once.

![The Connect AI screen](docs/images/connect-en.png)

1. **Feed the monster something first**, so there is something to test with.
2. **Press Connect AI at the top right.** It lists the AI tools found on this Mac: Claude Code, Codex, Claude Desktop, Cursor and Antigravity. Press Connect next to the one you use.
3. **Quit that AI completely, then open it again.** Closing the window is not enough because it keeps running. Switch to that AI and press ⌘Q. If you use it in Terminal, close that window and open a new one.
4. **Paste this to your AI:**

   ```
   Use DietDrop to read my newest item and tell me the key points.
   ```

5. The first time, the AI may ask whether it can use DietDrop. Allow it.

If it can tell you what is inside, you are connected. From then on, one press hands a converted file to it. See [How to use it](#how-to-use-it).

**Not working?** First make sure you really quit and reopened the AI in step 3, which is the most common cause. The Connect AI screen tells you whether Claude Desktop still needs a restart.

**Your AI is not in the list?** Web chats cannot connect. Press Copy content on a finished item and paste it. For other apps that support MCP, find Another AI on the same screen, press Copy and paste it into that app's MCP settings.

## How to use it

1. Drag files or folders to the monster, click its mouth to choose files, or paste a link.
2. When it is ready, DietDrop asks which AI should read it. Press the one you use. It opens with a prompt naming the file already filled in.
3. Press Return to send, and the AI reads it. If the message box is empty, press ⌘V first.

To ask about an older item again, press Ask AI on its row. You can also just tell your AI: "Analyze the latest one in DietDrop."

Your AI reads over [MCP](https://modelcontextprotocol.io). It can only read the output folder. It cannot change anything or reach your other files. When you press Connect, DietDrop adds only its own entry to that tool's settings. Config files it edits directly (Claude Desktop, Cursor, Antigravity) are backed up first.

If your AI does not support MCP, press Copy content on a finished item and paste the full Markdown.

### When does it save tokens?

| How you use it | Does it save? |
|---|---|
| Over MCP, asking about one part of a long file | Saves the most. The AI reads the overview, then only the section it needs |
| Over MCP, with a question that needs the whole file | Hardly at all. The AI still has to read everything |
| Copy content, from a PDF | Usually. Many AIs also read each PDF page as an image, and plain text leaves that part out. Charts are lost too |
| Copy content, from Excel, Word or plain text | Hardly at all, and sometimes slightly more. The gain is clean text that any AI can read |

Summaries written by the local model are for finding the right section, and their numbers can be wrong. Have your AI check the original text for anything important.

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
- **Token counts in the app are estimates,** not billing figures. “Save up to” means the case where the overview alone answers your question.
- **Local summaries can be wrong.** They help the AI find the right section. Check the section before quoting.
- **It cleans up after itself.** Videos without subtitles need their audio downloaded first, and that takes the most space. Once a transcript is more than 30 days old, DietDrop moves its audio file to the Trash the next time you open the app. Your Markdown and original files are never touched. Change the number of days or turn this off in Settings → Automatic cleanup.
- **Clear list only clears the screen.** Your converted files stay. To delete one, press Open folder on its row and move the whole folder to the Trash.
- **Pages and videos behind a sign-in do not work.**
- **Before downloading a video**, make sure the site's terms and your local law allow it.
- **Where your data goes:** conversion, recognition, transcription and summaries all run on your Mac. The network is used to fetch links you paste, to download tools, and when your own AI reads the content.
- **Web pages and documents can hide instructions aimed at AI.** The MCP server tells the AI to treat content as data, but that is not a guarantee. Be careful with sources you do not trust.

## If you get stuck

| What happens | What to do |
|---|---|
| The app will not open because the developer cannot be verified | Go to System Settings → Privacy & Security, scroll down and press Open Anyway. The button appears only after you try to open the app, and goes away after about an hour. If it is gone, open the app again |
| No Open Anyway button on a work or school Mac | Your administrator turned it off. Ask them to allow the app |
| Setup stops halfway | Check your network and disk space, then press Set everything up again. It continues from there |
| Something was not installed | It was skipped for lack of disk space. Free some, then open Settings → Install or check tools |
| macOS asks about access to Downloads or Desktop | Press Allow so DietDrop can read the files you drop in. To change it later, use System Settings → Privacy & Security → Files & Folders |
| Your AI cannot find DietDrop | After pressing Connect, quit that AI tool completely and open it again. Updating DietDrop does not disconnect anything. If you moved it, the Connect button comes back. Press it once |
| A video fails | DietDrop updates its downloader and tries again. If it still fails, the video probably needs a sign-in, is blocked in your region, or the site is blocking downloads for now |
| No summary | Ollama is not running or has no model. Converting still works |

Still stuck? Open an [issue](https://github.com/takeshihuang/dietdrop/issues) with a screenshot.

**Updating:** download the new `.dmg` and drag the app over the old one in Applications. Your tools, settings and converted files stay.

## Uninstall

Move the app to the Trash and delete `~/Library/Application Support/DietDrop`. Converted content is in `~/DietDrop`; keep it or delete it. Remove Ollama and its models separately.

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
