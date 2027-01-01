from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Callable

from .i18n import SUBTITLE_PRIORITY, current_lang, is_zh_hant, language_name, t
from .paths import atomic_write_text, safe_markdown_name, unique_dir_path
from .summarizer import OllamaSummarizer, summarize_chunks
from .tools import SUPPORT_DIR, progress, resolve_tool


Runner = Callable[..., subprocess.CompletedProcess]
# 已經下載好的模型資料夾優先，都沒有才從 Hugging Face 下載（約 1.6 GB，只下載一次）
LOCAL_WHISPER_MODELS = (
    SUPPORT_DIR / "models" / "whisper-large-v3-turbo",
    Path.home() / "SpeechInput" / "models" / "whisper-large-v3-turbo",
)
WHISPER_REPO = "mlx-community/whisper-large-v3-turbo"
TRADITIONAL_PROMPT = "以下是繁體中文的逐字稿。"
PARAGRAPH_SECONDS = 60
WHISPER_DEFAULT_MODEL = "small"  # tiny/base/small/medium/large — small 在 M4 上速度與品質平衡最好
TRANSCRIPT_CHUNK_CHARS = 7000


def build_video_pack(
    url: str,
    outbox: Path,
    download_audio: bool = True,
    transcribe_audio: bool = True,
    whisper_model: str = WHISPER_DEFAULT_MODEL,
    runner: Runner = subprocess.run,
    summarizer: OllamaSummarizer | None = None,
) -> dict[str, Any]:
    url = url.strip()
    if not url:
        raise ValueError("Video URL is required")

    existing = _find_existing_pack(outbox, url)
    if existing is not None:
        return _existing_pack_result(url, existing)

    progress(t("讀取影片資訊", "Reading video info"))
    metadata, metadata_error = _fetch_metadata(url, runner)
    title = str(metadata.get("title") or "video")
    pack_dir = _unique_video_pack_dir(outbox, title, url)
    media_dir = pack_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    transcript_text = ""
    transcript_status = "not_requested"
    transcript_source = f"openai-whisper {whisper_model}"
    # 先用影片自帶字幕：幾秒就好，不用下載音檔也不用跑 Whisper
    if transcribe_audio:
        transcript_text, transcript_source = _fetch_subtitles(url, metadata, pack_dir, runner)
        if transcript_text:
            transcript_status = "subtitles"

    audio_path = ""
    audio_status = "not_requested" if not transcript_text else "skipped_has_subtitles"
    if download_audio and not transcript_text:
        progress(t("沒有字幕，下載聲音", "No subtitles; downloading audio"))
        audio_path, audio_status = _download_audio(url, pack_dir, runner)

    if transcribe_audio and not transcript_text and audio_path and audio_status == "downloaded":
        backend: list[str] = []
        transcript_text, transcript_status = _transcribe_audio(
            audio_path, whisper_model, str(metadata.get("language") or ""), backend_out=backend
        )
        transcript_source = backend[0] if backend else transcript_source
    status = "video_pack_ready"
    if metadata_error and audio_status == "yt_dlp_missing":
        status = "video_pack_needs_ytdlp"
    return _write_pack(
        url, pack_dir, metadata, metadata_error, audio_path, audio_status,
        transcript_text, transcript_status, transcript_source, status, summarizer,
    )


def build_media_file_pack(source: Path, outbox: Path, summarizer: OllamaSummarizer | None = None) -> dict[str, Any]:
    """本機影片或錄音：直接轉錄原檔，不複製一份（影片通常很大）。"""
    pack_dir = unique_dir_path(outbox, safe_markdown_name(source.name).removesuffix(".md"))
    pack_dir.mkdir(parents=True, exist_ok=True)
    backend: list[str] = []
    text, status = _transcribe_audio(str(source), backend_out=backend)
    return _write_pack(
        str(source), pack_dir, {"title": source.stem}, "", str(source), "local_file",
        text, status, backend[0] if backend else "", "video_pack_ready", summarizer,
    )


def _write_pack(
    url: str,
    pack_dir: Path,
    metadata: dict[str, Any],
    metadata_error: str,
    audio_path: str,
    audio_status: str,
    transcript_text: str,
    transcript_status: str,
    transcript_source: str,
    status: str,
    summarizer: OllamaSummarizer | None,
) -> dict[str, Any]:
    metadata_path = pack_dir / "metadata.md"
    brief_path = pack_dir / "brief.md"
    outline_path = pack_dir / "outline.md"
    transcript_path = pack_dir / "transcript.md"
    transcript_summary_path = pack_dir / "transcript-summary.md"
    ask_path = pack_dir / "ask-codex.md"

    transcript_chunk_paths: list[Path] = []
    summary, summary_status = "", "not_requested"
    if transcript_text:
        transcript_chunk_paths = _write_transcript_chunks(transcript_text, pack_dir / "transcript-chunks")
        summary, summary_status = summarize_chunks(_split_transcript_chunks(transcript_text), summarizer)

    # 寫進包裡的路徑用相對路徑；handoff_text 給 AI 工具用，維持絕對路徑
    def rel(path: Path | str) -> Path | str:
        if not path or not Path(path).is_relative_to(pack_dir):
            return path  # 本機影音檔留在原位置，用絕對路徑
        return Path(os.path.relpath(path, pack_dir))

    abs_audio_path = audio_path
    audio_path = rel(audio_path)
    atomic_write_text(metadata_path, _render_metadata(url, metadata, metadata_error, audio_status, audio_path))
    atomic_write_text(brief_path, _render_brief(url, metadata, metadata_error, audio_status, audio_path, transcript_status))
    atomic_write_text(outline_path, _render_outline(url, metadata, audio_status, audio_path, rel(transcript_summary_path), [rel(p) for p in transcript_chunk_paths]))
    if transcript_text:
        atomic_write_text(transcript_path, _render_transcript(transcript_text, audio_path, transcript_source))
        atomic_write_text(transcript_summary_path, _render_transcript_summary(transcript_text, rel(transcript_path), transcript_chunk_paths, summary))
    else:
        atomic_write_text(transcript_path, _render_transcript_placeholder(audio_status, audio_path, transcript_status))
        atomic_write_text(transcript_summary_path, _render_transcript_summary_placeholder(transcript_status, rel(transcript_path), audio_path))
    atomic_write_text(ask_path, _render_ask_prompt(url, rel(brief_path), rel(outline_path), rel(transcript_summary_path), rel(transcript_path), [rel(p) for p in transcript_chunk_paths], audio_path))

    audio_path = abs_audio_path
    handoff_text = _render_handoff_text(ask_path, brief_path, outline_path, transcript_summary_path, transcript_path, audio_path)
    return {
        "source": url,
        "pack_dir": str(pack_dir),
        "metadata_path": str(metadata_path),
        "brief_path": str(brief_path),
        "outline_path": str(outline_path),
        "transcript_path": str(transcript_path),
        "transcript_summary_path": str(transcript_summary_path),
        "transcript_chunks": [str(path) for path in transcript_chunk_paths],
        "ask_path": str(ask_path),
        "audio_path": audio_path,
        "audio_status": audio_status,
        "transcript_status": transcript_status,
        "title": str(metadata.get("title") or "video"),
        "summary_status": summary_status,
        "handoff_text": handoff_text,
        "status": status,
    }


def _fetch_metadata(url: str, runner: Runner) -> tuple[dict[str, Any], str]:
    yt_dlp = resolve_tool("yt-dlp")
    if yt_dlp is None:
        return {}, "yt-dlp is not installed"
    try:
        result = runner(
            [yt_dlp, "--no-playlist", "--dump-json", url],
            text=True,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return {}, "yt-dlp is not installed"

    if result.returncode != 0:
        return {}, (result.stderr or result.stdout or "yt-dlp metadata failed").strip()
    try:
        return json.loads(result.stdout), ""
    except json.JSONDecodeError as exc:
        return {}, f"Unable to parse yt-dlp metadata: {exc}"


def _download_audio(url: str, pack_dir: Path, runner: Runner) -> tuple[str, str]:
    media_dir = pack_dir / "media"
    yt_dlp = resolve_tool("yt-dlp")
    if yt_dlp is None:
        return "", "yt_dlp_missing"
    # -x 抽音軌需要 ffprobe；沒有就直接下載原本的音軌，Whisper 一樣讀得懂
    extract = ["-x", "--audio-format", "m4a", "--audio-quality", "0"] if resolve_tool("ffprobe") else ["-f", "bestaudio/best"]
    command = [
        yt_dlp,
        "--no-playlist",
        *extract,
        "-o",
        "media/audio.%(ext)s",
        url,
    ]
    ffmpeg = resolve_tool("ffmpeg")
    if ffmpeg:
        command[1:1] = ["--ffmpeg-location", str(Path(ffmpeg).parent)]
    try:
        result = runner(
            command,
            cwd=pack_dir,
            text=True,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return "", "yt_dlp_missing"

    audio_files = sorted(media_dir.glob("audio.*"))
    if result.returncode == 0 and audio_files:
        return str(audio_files[0]), "downloaded"
    error = (result.stderr or result.stdout or "audio download failed").strip()
    return "", f"download_failed: {error}"


def _url_digest(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]


def _find_existing_pack(outbox: Path, url: str) -> Path | None:
    """outbox 裡已有同網址、且逐字稿成功的影片包就回傳；轉錄失敗的不算，讓使用者能重做。"""
    # shortcut: 只比對網址雜湊，youtu.be 短網址和 watch?v= 會被當成不同影片；常遇到再改用影片 ID 比對
    if not outbox.is_dir():
        return None
    pattern = re.compile(rf"-{_url_digest(url)}(-\d+)?$")
    for path in sorted(outbox.iterdir()):
        if path.is_dir() and pattern.search(path.name) and any((path / "transcript-chunks").glob("chunk-*.md")):
            return path
    return None


def _existing_pack_result(url: str, pack_dir: Path) -> dict[str, Any]:
    chunks = sorted((pack_dir / "transcript-chunks").glob("chunk-*.md"))
    audio_files = sorted((pack_dir / "media").glob("audio.*"))
    audio_path = str(audio_files[0]) if audio_files else ""
    paths = {name: pack_dir / f"{name}.md" for name in ("metadata", "brief", "outline", "transcript", "transcript-summary", "ask-codex")}
    return {
        "source": url,
        "pack_dir": str(pack_dir),
        "metadata_path": str(paths["metadata"]),
        "brief_path": str(paths["brief"]),
        "outline_path": str(paths["outline"]),
        "transcript_path": str(paths["transcript"]),
        "transcript_summary_path": str(paths["transcript-summary"]),
        "transcript_chunks": [str(path) for path in chunks],
        "ask_path": str(paths["ask-codex"]),
        "audio_path": audio_path,
        "audio_status": "reused_existing",
        "transcript_status": "reused_existing",
        "handoff_text": _render_handoff_text(
            paths["ask-codex"], paths["brief"], paths["outline"], paths["transcript-summary"], paths["transcript"], audio_path
        ),
        "status": "video_pack_exists",
    }


def _unique_video_pack_dir(outbox: Path, title: str, url: str) -> Path:
    filename = safe_markdown_name(f"{title}-{_url_digest(url)}.md").removesuffix(".md")
    return unique_dir_path(outbox, filename)


def _render_metadata(url: str, metadata: dict[str, Any], metadata_error: str, audio_status: str, audio_path: str) -> str:
    lines = [
        "# Video Metadata",
        "",
        f"- URL: `{url}`",
        f"- Title: `{metadata.get('title', 'unknown')}`",
        f"- Uploader: `{metadata.get('uploader', 'unknown')}`",
        f"- Duration seconds: `{metadata.get('duration', 'unknown')}`",
        f"- Audio status: `{audio_status}`",
    ]
    if audio_path:
        lines.append(f"- Audio file: `{audio_path}`")
    if metadata_error:
        lines.extend(["", "## Metadata error", "", metadata_error])
    return "\n".join(lines) + "\n"


def _render_brief(url: str, metadata: dict[str, Any], metadata_error: str, audio_status: str, audio_path: str, transcript_status: str = "") -> str:
    lines = [
        f"# Brief: {metadata.get('title', 'Video URL')}",
        "",
        "## How to use this pack",
        "",
        "Start with `outline.md` and `transcript-summary.md`. If there is no transcript, use the downloaded audio in `media/` for transcription.",
        "",
        "## Source",
        "",
        f"- URL: `{url}`",
        f"- Audio status: `{audio_status}`",
        f"- Transcript status: `{transcript_status or 'not_requested'}`",
    ]
    if audio_path:
        lines.append(f"- Audio file: `{audio_path}`")
    if metadata_error:
        lines.extend(["", "## Tool status", "", f"`{metadata_error}`"])
    return "\n".join(lines) + "\n"


def _render_outline(
    url: str,
    metadata: dict[str, Any],
    audio_status: str,
    audio_path: str,
    transcript_summary_path: Path,
    transcript_chunk_paths: list[Path],
) -> str:
    lines = [
        "# Video Outline",
        "",
        f"- URL: `{url}`",
        f"- Title: `{metadata.get('title', 'unknown')}`",
        f"- Duration seconds: `{metadata.get('duration', 'unknown')}`",
        f"- Audio status: `{audio_status}`",
        "",
        "## Token-saving rule",
        "",
        "Read `brief.md`, this outline, and `transcript-summary.md` first. Avoid full `transcript.md` unless deeper evidence is required.",
        "",
        "## Transcript Map",
        "",
        f"- Summary: `{transcript_summary_path}`",
        f"- Full transcript: `transcript.md`",
        f"- Transcript chunks: `{len(transcript_chunk_paths)}`",
    ]
    if transcript_chunk_paths:
        lines.extend(["", "## Transcript Chunks", ""])
        lines.extend([f"- `{path}`" for path in transcript_chunk_paths])
    if audio_path:
        lines.extend(["", "## Audio", "", f"- `{audio_path}`"])
    return "\n".join(lines) + "\n"


def _ensure_ffmpeg_on_path() -> bool:
    """確保 ffmpeg 所在目錄在 PATH 中。

    從 Finder 啟動 app 時，PATH 不會包含 /opt/homebrew/bin，
    導致 openai-whisper 內部以 subprocess 呼叫 ffmpeg 時失敗
    （[Errno 2] No such file or directory: 'ffmpeg'）。
    這裡用 resolve_tool 找到 ffmpeg 後，把它的目錄注入 PATH。
    回傳 True 代表 PATH 上已有可用的 ffmpeg。
    """
    ffmpeg = resolve_tool("ffmpeg")
    if not ffmpeg:
        return False
    ffmpeg_dir = str(Path(ffmpeg).parent)
    current_path = os.environ.get("PATH", "")
    path_parts = current_path.split(os.pathsep) if current_path else []
    if ffmpeg_dir not in path_parts:
        os.environ["PATH"] = os.pathsep.join([ffmpeg_dir, *path_parts]) if path_parts else ffmpeg_dir
    return True


def _transcribe_audio(
    audio_path: str, model: str = WHISPER_DEFAULT_MODEL, language: str = "", backend_out: list[str] | None = None
) -> tuple[str, str]:
    """把音檔轉成逐字稿，回傳 (文字, 狀態)；實際用了哪個模型會放進 backend_out。"""
    backend_out = backend_out if backend_out is not None else []
    if not _ensure_ffmpeg_on_path():
        return "", "transcription_failed: ffmpeg not found (install via `brew install ffmpeg`)"
    progress(t("轉錄中，長影片要幾分鐘", "Transcribing; long files take a few minutes"))
    text = _transcribe_with_mlx(audio_path, language)
    if text:
        backend_out.append("mlx-whisper large-v3-turbo")
        return text, "transcribed"
    backend_out.append(f"openai-whisper {model}")
    return _transcribe_with_openai_whisper(audio_path, model)


def whisper_model_path() -> str:
    for folder in LOCAL_WHISPER_MODELS:
        if folder.is_dir():
            return str(folder)
    return WHISPER_REPO


def _transcribe_with_mlx(audio_path: str, language: str) -> str:
    try:
        import mlx_whisper  # type: ignore

        model = whisper_model_path()
        # 下載進度和套件訊息都不能混進 stdout 的 JSON
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            language = language or _detect_language(audio_path, model)
            # 中文語音才給繁體提示；外語給了中文提示，Whisper 會把它翻成中文
            prompt = TRADITIONAL_PROMPT if language.startswith("zh") and is_zh_hant() else None
            result = mlx_whisper.transcribe(audio_path, path_or_hf_repo=model, initial_prompt=prompt, verbose=None)
    except Exception:
        return ""
    return _format_result(result)


def _detect_language(audio_path: str, model: str) -> str:
    """只聽開頭 30 秒判斷語言。"""
    import mlx_whisper  # type: ignore
    from mlx_whisper.audio import SAMPLE_RATE, load_audio  # type: ignore

    return str(mlx_whisper.transcribe(load_audio(audio_path)[: SAMPLE_RATE * 30], path_or_hf_repo=model, verbose=None).get("language") or "")


def _transcribe_with_openai_whisper(audio_path: str, model: str) -> tuple[str, str]:
    try:
        import whisper  # type: ignore
    except ImportError:
        return "", "whisper_not_installed"

    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            loaded_model = whisper.load_model(model)
            result = loaded_model.transcribe(audio_path, verbose=False)
        text = _format_result(result)
        if not text:
            return "", "transcription_empty"
        return text, "transcribed"
    except Exception as exc:
        return "", f"transcription_failed: {exc}"


def _format_result(result: dict[str, Any]) -> str:
    segments = [(float(s.get("start", 0)), str(s.get("text", ""))) for s in result.get("segments") or []]
    return format_timed_lines(segments) if segments else str(result.get("text", "")).strip()


def format_timed_lines(segments: list[tuple[float, str]]) -> str:
    """每句前面加 [分:秒]，每約一分鐘分一段，讓切段落時不會從句子中間切開。"""
    paragraphs: list[list[str]] = []
    paragraph_start = None
    for start, text in segments:
        text = text.strip()
        if not text:
            continue
        if paragraph_start is None or start - paragraph_start >= PARAGRAPH_SECONDS:
            paragraphs.append([])
            paragraph_start = start
        minutes, seconds = divmod(int(start), 60)
        paragraphs[-1].append(f"[{minutes:02d}:{seconds:02d}] {text}")
    return "\n\n".join("\n".join(lines) for lines in paragraphs)


def choose_subtitle(metadata: dict[str, Any]) -> tuple[str, bool] | None:
    """回傳 (語言代碼, 是否自動字幕)。人工字幕優先；自動字幕只用原始語言（-orig），不用機器翻譯版。"""
    manual = {k: v for k, v in (metadata.get("subtitles") or {}).items() if k != "live_chat" and _has_vtt(v)}
    language = str(metadata.get("language") or "")
    for code in (*SUBTITLE_PRIORITY[current_lang()], language, "en"):
        if code and code in manual:
            return code, False
    if manual:
        return sorted(manual)[0], False
    for code, formats in (metadata.get("automatic_captions") or {}).items():
        if code.endswith("-orig") and _has_vtt(formats):
            return code, True
    return None


def _has_vtt(formats: Any) -> bool:
    return any(isinstance(f, dict) and f.get("ext") == "vtt" for f in formats or [])


def _fetch_subtitles(url: str, metadata: dict[str, Any], pack_dir: Path, runner: Runner) -> tuple[str, str]:
    choice = choose_subtitle(metadata)
    yt_dlp = resolve_tool("yt-dlp")
    if choice is None or yt_dlp is None:
        return "", ""
    code, is_auto = choice
    command = [
        yt_dlp, "--no-playlist", "--skip-download", "--write-auto-subs" if is_auto else "--write-subs",
        "--sub-langs", code, "--sub-format", "vtt", "-o", "media/subs.%(ext)s", url,
    ]
    try:
        runner(command, cwd=pack_dir, text=True, capture_output=True, check=False)
    except FileNotFoundError:
        return "", ""
    files = sorted((pack_dir / "media").glob("subs*.vtt"))
    if not files:
        return "", ""
    text = format_timed_lines(parse_vtt(files[0].read_text(encoding="utf-8", errors="replace")))
    return text, f"{'自動' if is_auto else '人工'}字幕 ({code})"


def parse_vtt(content: str) -> list[tuple[float, str]]:
    """把 WebVTT 轉成 (秒數, 文字)；自動字幕每行會在下一格重複出現，所以跳過和上一行相同的。"""
    lines: list[tuple[float, str]] = []
    start = 0.0
    for raw in content.splitlines():
        if "-->" in raw:
            parts = raw.split("-->")[0].strip().replace(",", ".").split(":")  # hh:mm:ss.mmm 或 mm:ss.mmm
            start = sum(float(part) * 60**i for i, part in enumerate(reversed(parts)))
            continue
        text = re.sub(r"<[^>]+>", "", raw).strip()
        if not text or text == "WEBVTT" or raw.startswith(("Kind:", "Language:", "NOTE")) or text.isdigit():
            continue
        if lines and lines[-1][1] == text:
            continue
        lines.append((start, text))
    return lines


def _render_transcript(transcript_text: str, audio_path: str, model: str) -> str:
    lines = [
        "# Transcript",
        "",
        f"- Transcribed by: `{model}`",
        f"- Audio file: `{audio_path}`",
        "",
        "## 逐字稿內容",
        "",
        transcript_text,
        "",
    ]
    return "\n".join(lines)


def _write_transcript_chunks(transcript_text: str, chunks_dir: Path, chunk_chars: int = TRANSCRIPT_CHUNK_CHARS) -> list[Path]:
    chunks_dir.mkdir(parents=True, exist_ok=True)
    chunks = _split_transcript_chunks(transcript_text, chunk_chars)
    paths: list[Path] = []
    for index, chunk in enumerate(chunks, start=1):
        path = chunks_dir / f"chunk-{index:03}.md"
        atomic_write_text(path, _render_transcript_chunk(index, len(chunks), chunk))
        paths.append(path)
    return paths


def _split_transcript_chunks(transcript_text: str, chunk_chars: int = TRANSCRIPT_CHUNK_CHARS) -> list[str]:
    text = transcript_text.strip()
    if not text:
        return []
    paragraphs = text.split("\n\n")
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    limit = max(1000, chunk_chars)
    for paragraph in paragraphs:
        if len(paragraph) > limit:
            if current:
                chunks.append("\n\n".join(current).strip())
                current = []
                current_len = 0
            chunks.extend(paragraph[start:start + limit].strip() for start in range(0, len(paragraph), limit))
            continue
        paragraph_len = len(paragraph) + 2
        if current and current_len + paragraph_len > limit:
            chunks.append("\n\n".join(current).strip())
            current = []
            current_len = 0
        current.append(paragraph)
        current_len += paragraph_len
    if current:
        chunks.append("\n\n".join(current).strip())
    return chunks


def _render_transcript_chunk(index: int, total: int, chunk: str) -> str:
    return "\n".join([
        f"# Transcript Chunk {index:03} / {total:03}",
        "",
        chunk.strip(),
        "",
    ])


def _render_transcript_summary(transcript_text: str, transcript_path: Path, chunk_paths: list[Path], summary: str = "") -> str:
    if summary:
        section = ["## Section Summary", "", summary]
    else:
        excerpt = transcript_text.strip()[:1800]
        if len(transcript_text.strip()) > 1800:
            excerpt += "..."
        section = ["## Opening Excerpt (not a summary)", "", excerpt or "No transcript preview available."]
    return "\n".join([
        "# Transcript Summary",
        "",
        "Use this file first for a fast read. Open `transcript-chunks/` only when exact evidence is needed.",
        "",
        f"- Full transcript: `{transcript_path}`",
        f"- Transcript chunks: `{len(chunk_paths)}`",
        "",
        *section,
        "",
    ])


def _render_transcript_summary_placeholder(transcript_status: str, transcript_path: Path, audio_path: str) -> str:
    lines = [
        "# Transcript Summary",
        "",
        "Transcript summary is not available because transcript generation did not complete.",
        "",
        f"- Transcript status: `{transcript_status or 'not_requested'}`",
        f"- Full transcript placeholder: `{transcript_path}`",
    ]
    if audio_path:
        lines.append(f"- Audio file for repair: `{audio_path}`")
    return "\n".join(lines) + "\n"


def _render_transcript_placeholder(audio_status: str, audio_path: str, transcript_status: str = "") -> str:
    lines = [
        "# Transcript",
        "",
        "No transcript has been generated yet.",
        "",
        f"- Audio status: `{audio_status}`",
    ]
    if transcript_status:
        lines.append(f"- Transcript status: `{transcript_status}`")
    if audio_path:
        lines.append(f"- Audio file for transcription: `{audio_path}`")
    return "\n".join(lines) + "\n"


def _render_ask_prompt(
    url: str,
    brief_path: Path,
    outline_path: Path,
    transcript_summary_path: Path,
    transcript_path: Path,
    transcript_chunk_paths: list[Path],
    audio_path: str,
) -> str:
    if not is_zh_hant():
        lines = [
            "# Ask AI: Video Pack",
            "",
            f"Analyze this video pack and answer in {language_name()}.",
            "",
            "(Paths are relative to the folder that holds this file.)",
            "",
            "Read first:",
            f"- `{brief_path}`",
            f"- `{outline_path}`",
            f"- `{transcript_summary_path}`",
            "",
            "Do not read the whole transcript first. Open only the matching chunk when you need exact wording.",
            f"- Full transcript: `{transcript_path}`",
            *[f"- `{path}`" for path in transcript_chunk_paths[:20]],
        ]
        if audio_path:
            lines.append(f"- Audio: `{audio_path}`")
        return "\n".join([*lines, "", f"Source: {url}", ""])
    lines = [
        "# Ask Codex / Claude Code: Video Pack",
        "",
        "請用繁體中文分析這份影片資料包。",
        "",
        "（以下路徑都相對於這個檔案所在的資料夾）",
        "",
        "請先讀：",
        f"- `{brief_path}`",
        f"- `{outline_path}`",
        f"- `{transcript_summary_path}`",
        "",
        "不要先讀完整 transcript.md；只有需要逐字證據時，才讀 transcript-chunks 裡的相關片段。",
        f"- 完整逐字稿：`{transcript_path}`",
    ]
    if transcript_chunk_paths:
        lines.extend(["", "可查證片段："])
        lines.extend([f"- `{path}`" for path in transcript_chunk_paths[:20]])
    lines.extend(["", "如果 transcript.md 沒有內容，請使用音訊檔做轉錄後再分析。"])
    if audio_path:
        lines.append(f"- `{audio_path}`")
    lines.extend(["", f"原始影片 URL：{url}", ""])
    return "\n".join(lines)


def _render_handoff_text(
    ask_path: Path,
    brief_path: Path,
    outline_path: Path,
    transcript_summary_path: Path,
    transcript_path: Path,
    audio_path: str,
) -> str:
    if not is_zh_hant():
        return "\n".join([
            f"Analyze this local video pack and answer in {language_name()}.",
            "",
            f"Start here: {ask_path}",
            f"Read first: {brief_path}",
            f"Then: {outline_path}",
            f"Transcript summary: {transcript_summary_path}",
            "",
            "Use transcript-summary.md and transcript-chunks/. Do not read the full transcript unless you need all of it.",
        ])
    lines = [
        "請用繁體中文分析這份本機 Video Analysis Pack。",
        "",
        f"入口提示：{ask_path}",
        f"先讀：{brief_path}",
        f"再讀：{outline_path}",
        f"逐字稿摘要：{transcript_summary_path}",
        f"完整逐字稿：{transcript_path}",
        "",
        "請先用 transcript-summary.md 和 transcript-chunks/ 分析；不要直接讀完整 transcript.md，除非需要完整證據。",
        "如果 transcript.md 沒有內容，請使用 media/ 裡的音訊檔轉錄，避免直接要求我貼整段影片內容。",
    ]
    if audio_path:
        lines.append(f"音訊檔：{audio_path}")
    elif not any((ask_path.parent / "transcript-chunks").glob("chunk-*.md")):
        lines.append("音訊檔：media/ 內可能尚未建立，請先確認 yt-dlp 是否可用。")
    return "\n".join(lines)
