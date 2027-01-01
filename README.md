# DietDrop

**[English](README.en.md)** · 繁體中文

**檔案、影片丟進去，幫 AI 省 token。**

影片、錄音、文件、網頁都丟進同一個窗口，DietDrop 先在你的電腦上整理成 Markdown。接著跟 Claude 或 Codex 說一聲，AI 會自己來讀重點，需要細節才翻那一段，不用複製貼上，也不用一次吞下全文。

（diet 是幫 token 減肥，跟飲食無關。）

![DietDrop 吃下檔案、嚼一嚼、吐出精簡版的動畫](docs/images/demo.gif)

## 下載

到 **[Releases](https://github.com/takeshihuang/dietdrop/releases/latest)** 下載 `.dmg`。

需要 macOS 13 以上、Apple 晶片（M1 之後）的 Mac。

1. 打開 `.dmg`，把 DietDrop 拖進「應用程式」。
2. 第一次打開時，macOS 會說無法驗證開發者，因為這個 App 沒有付費的 Apple 開發者簽章。按「完成」，再到「系統設定 → 隱私權與安全性」，往下捲，按「強制打開」。
3. 安裝精靈會自己跳出來。先按一次「安裝」裝好基本工具，再選其他想要的功能。全程不用開終端機。

安裝精靈會看你的晶片、記憶體和硬碟空間，標出哪個本機模型跑得順、哪個跑不動。

| 項目 | 做什麼用 | 大約多大 |
|---|---|---|
| 基本工具（必要） | 文件、網頁、有字幕的影片 | 0.7 GB |
| 文字辨識 | 掃描版 PDF、圖片裡的文字 | 0.1 GB |
| 語音轉文字 | 錄音、沒有字幕的影片 | 2.6 GB |
| Ollama 加本機模型 | 先在電腦上做好逐段摘要 | 0.8 GB，加上模型 0.8 GB 起 |

## 怎麼用

1. 把檔案、資料夾拖給小怪獸，或點牠的嘴巴選檔案，網址用貼的。
2. 到你的 AI 說：「分析 DietDrop 最新那份。」

第 2 步要先連接一次：按右上角「連接 AI」，照畫面把指令貼給 Claude Code 或 Codex，或把設定加進 Claude Desktop、Cursor。這是透過 [MCP](https://modelcontextprotocol.io) 連線，AI 只能讀輸出資料夾，不能修改，也碰不到其他檔案。

你的 AI 不支援 MCP 的話，在完成的項目按「複製重點」貼過去就好。

## 支援哪些東西

| 丟什麼 | 怎麼處理 |
|---|---|
| PDF、Word、Excel、PowerPoint、EPUB、HTML、CSV、純文字 | 用 Microsoft MarkItDown 轉成 Markdown |
| 掃描版 PDF | 一頁一頁辨識文字，最多 100 頁 |
| YouTube、Vimeo、Bilibili 等影片網址 | 先抓字幕，沒有字幕才下載聲音轉錄 |
| 影片檔、錄音檔 | 在本機轉錄，附時間戳 |
| 網頁 | 抓內文 |
| 資料夾 | 裡面的檔案逐一處理，最多 200 個 |

## 注意事項

- **圖片建議直接交給 AI。** 轉成文字不會比較省 token，還會漏掉畫面、顏色和版面。丟圖片進來時 App 會提醒你；只想取出圖裡的文字才轉。
- **省多少看內容。** 長文件和長影片差很多，一兩頁的短文件幾乎沒差。畫面上的 token 數是估算，不是帳單數字。
- **本機摘要可能有錯。** 它的用途是幫 AI 找到該讀哪一段，引用前請看原段落。
- **需要登入的網頁和影片抓不到。**
- **下載影片前**，請自己確認符合該網站的條款和當地法律。
- **你的資料留在哪裡：** 轉換、辨識、轉錄、摘要都在你的電腦上做。會連網的只有抓你貼的網址、下載工具，還有你自己用的 AI 來讀內容的時候。
- **網頁和文件可能藏有針對 AI 的指令。** MCP 會提醒 AI 把內容當資料看，但不保證擋得住，來路不明的內容請留意。

## 移除

把 App 丟進垃圾桶，再刪掉 `~/Library/Application Support/DietDrop`。轉好的內容在 `~/Documents/DietDrop`，要留要刪都可以。Ollama 和它的模型要另外移除。

## 語言

介面有繁體中文、简体中文、English、日本語、한국어。想加別的語言，複製 [`src/locales/en.json`](src/locales/en.json) 翻譯，在 [`src/i18n.ts`](src/i18n.ts) 加一行，送 PR 過來。

## 開發

```
介面 src/ ──▶ Rust src-tauri/ ──子程序──▶ Python dietdrop/
AI 工具 ──MCP（stdio）──▶ dietdrop/mcp_server.py
```

需要 Node.js、Rust，以及 Python 3.11 以上。測試另外要有 `yt-dlp` 和 `ffmpeg`。

```bash
npm install
python3 -m pip install 'markitdown[all]' pytest
python3 -m pytest tests
npm run tauri dev
npm run tauri build
```

## 授權

[MIT](LICENSE)。用到的其他軟體列在 [THIRD_PARTY.md](THIRD_PARTY.md)。
