# Third-party software

The app itself is built with [Tauri](https://github.com/tauri-apps/tauri) (MIT or Apache-2.0).

Nothing below is bundled in the download. The setup assistant fetches each item from its official source, and only when the user presses Install. Each keeps its own license.

| Component | Used for | License |
|---|---|---|
| [MarkItDown](https://github.com/microsoft/markitdown) (Microsoft) | Documents and web pages to Markdown | MIT |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Video subtitles and audio | Unlicense |
| [Deno](https://github.com/denoland/deno) | Needed by yt-dlp for YouTube | MIT |
| [FFmpeg](https://ffmpeg.org/legal.html), via [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | Reading audio and video | LGPL/GPL (FFmpeg), BSD-2-Clause (wrapper) |
| [ocrmac](https://github.com/straussmaximilian/ocrmac) | macOS text recognition | MIT |
| [mlx-whisper](https://github.com/ml-explore/mlx-examples) | Speech to text | MIT |
| [uv](https://github.com/astral-sh/uv) | Private Python environment | MIT or Apache-2.0 |
| [Ollama](https://github.com/ollama/ollama) | Local models | MIT |
| [Gemma](https://ai.google.dev/gemma/terms) models | Local summaries | Gemma Terms of Use |
