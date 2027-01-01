# DietDrop

**[English](README.en.md)** · 繁體中文

**檔案、影片丟進去，幫 AI 省 token。**

影片、錄音、文件、網頁都丟進同一個窗口，DietDrop 先在你的電腦上整理成 Markdown。接著跟 Claude 或 Codex 說一聲，AI 會自己來讀重點，需要細節才翻那一段，不用複製貼上，也不用一次吞下全文。

裡面住著一隻 **Markdown Creature**：吃進去很胖，吐出來很瘦。（減肥的是 token，跟飲食無關。）

![DietDrop 吃下檔案、嚼一嚼、吐出精簡版的動畫](docs/images/demo.gif)

## 下載

到 **[Releases](https://github.com/takeshihuang/dietdrop/releases/latest)** 下載 `.dmg`。

需要 macOS 14 以上、Apple 晶片（M1 之後）的 Mac。Intel 晶片的 Mac 和 Windows 目前不能用。

1. 打開 `.dmg`，把 DietDrop 拖進「應用程式」。
2. 第一次打開時，macOS 會說無法驗證開發者，因為這個 App 沒有付費的 Apple 開發者簽章。按「完成」，再到「系統設定 → 隱私權與安全性」，往下捲，按「強制打開」。
3. 按「一鍵裝好」。它會看你的記憶體和硬碟空間，只裝這台跑得動的。全程不用開終端機，也不用先裝別的東西。
4. 裝完按「連接 AI」，再按一次「連接」，Claude Code、Codex、Claude Desktop 或 Cursor 就接上了。

想自己挑要裝什麼，打開「自己選」：

| 項目 | 做什麼用 | 大約多大 |
|---|---|---|
| 基本工具（必要） | 文件、網頁、有字幕的影片 | 0.7 GB |
| 文字辨識 | 掃描版 PDF、圖片裡的文字 | 0.1 GB |
| 語音轉文字 | 錄音、沒有字幕的影片 | 2.6 GB |
| Ollama 加本機模型 | 先在電腦上做好逐段摘要 | 0.8 GB，加上模型 3.4 GB 起 |

### 電腦要多好？

**轉成 Markdown 不需要本機模型**，支援的 Mac 都能用。本機模型只負責先做逐段摘要，沒裝的話，AI 會改看大綱和開頭節錄。

| 記憶體 | 本機模型 |
|---|---|
| 8 GB | `gemma3:4b` 跑得動，但電腦會變慢，可以不裝 |
| 16 GB | `gemma3:4b` 順暢 |
| 24 GB 以上 | `gemma3:12b` 順暢 |
| 48 GB 以上 | `gemma3:27b` 順暢 |

順不順是照模型大小和記憶體估的。比 4b 小的模型摘要品質不夠，所以不提供。

**一定要用 Ollama 嗎？** 不用。「一鍵裝好」會幫你裝 Ollama，因為最省事。已經在用 [LM Studio](https://lmstudio.ai) 的話，打開它的本機伺服器（預設連接埠 1234，內容長度建議 8192 以上），DietDrop 會直接用你現有的模型，不會再裝 Ollama。兩個都不裝也能轉檔。

## 怎麼用

1. 把檔案、資料夾拖給小怪獸，或點牠的嘴巴選檔案，網址用貼的。
2. 到你的 AI 說：「分析 DietDrop 最新那份。」

AI 是透過 [MCP](https://modelcontextprotocol.io) 來讀的，只能讀輸出資料夾，不能修改，也碰不到其他檔案。按「連接」時，DietDrop 只會在該工具的設定裡加上自己這一筆；直接改設定檔的（Claude Desktop、Cursor）會先備份。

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

轉不了的：有密碼或防拷保護的檔案、需要登入的內容、沒有文字的圖片、沒有人聲的影片。手寫字和模糊的掃描檔可能認錯。

## 注意事項

- **圖片建議直接交給 AI。** 轉成文字不會比較省 token，還會漏掉畫面、顏色和版面。丟圖片進來時 App 會提醒你；只想取出圖裡的文字才轉。
- **省多少看內容。** 長文件和長影片差很多，一兩頁的短文件幾乎沒差。畫面上的 token 數是估算，不是帳單數字。
- **本機摘要可能有錯。** 它的用途是幫 AI 找到該讀哪一段，引用前請看原段落。
- **需要登入的網頁和影片抓不到。**
- **下載影片前**，請自己確認符合該網站的條款和當地法律。
- **你的資料留在哪裡：** 轉換、辨識、轉錄、摘要都在你的電腦上做。會連網的只有抓你貼的網址、下載工具，還有你自己用的 AI 來讀內容的時候。
- **網頁和文件可能藏有針對 AI 的指令。** MCP 會提醒 AI 把內容當資料看，但不保證擋得住，來路不明的內容請留意。

## 卡住了怎麼辦

| 遇到什麼 | 怎麼做 |
|---|---|
| 打不開，說「無法驗證開發者」 | 到「系統設定 → 隱私權與安全性」，往下捲按「強制打開」。這個選項要先試著打開一次才會出現，約一小時後會消失，不見了就再打開一次 App |
| 公司或學校的電腦沒有「強制打開」 | 管理員關掉了，要請他們放行 |
| 安裝到一半失敗 | 看一下網路和硬碟空間，再按一次「一鍵裝好」，會接著裝 |
| 有功能沒裝到 | 硬碟不夠時會先跳過。清出空間，到「設定 → 安裝或檢查工具」再按一次 |
| macOS 問能不能取用「下載項目」或「桌面」 | 按「允許」，DietDrop 才讀得到你丟進來的檔案。按錯了，到「系統設定 → 隱私權與安全性 → 檔案與檔案夾」打開 |
| AI 說找不到 DietDrop | 按「連接」之後，要把那個 AI 工具完全關掉再重開。搬動過 DietDrop 的位置，就重按一次「重新連接」 |
| 影片抓不到 | DietDrop 會自動更新下載工具再試一次。還是不行，多半是影片要登入、有地區限制，或網站暫時擋了下載 |
| 摘要沒出現 | Ollama 沒在執行，或沒有裝模型。不影響轉檔 |

還是不行就到 [Issues](https://github.com/takeshihuang/dietdrop/issues) 貼上畫面截圖。

**更新：** 下載新版的 `.dmg`，把 App 拖進「應用程式」蓋過去。已裝好的工具、設定和轉好的內容都會留著。

## 移除

把 App 丟進垃圾桶，再刪掉 `~/Library/Application Support/DietDrop`。轉好的內容在 `~/DietDrop`，要留要刪都可以。Ollama 和它的模型要另外移除。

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
