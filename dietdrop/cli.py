from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .analysis_pack import build_analysis_pack
from .cleanup import clean_audio
from .connect import ai_tools, ask_ai, connect_ai
from .inputs import expand_inputs, process_input
from .local_ai import RECOMMENDED_MODEL, inspect_local_ai, test_summary
from .paths import SYSTEM_FILE_NAMES, is_user_source_file
from .pipeline import ConversionPipeline, PipelineConfig, import_pack_to_obsidian, import_to_obsidian
from .setup_env import environment_status, install_component, install_model
from .summarizer import OllamaSummarizer
from .summary_refresh import refresh_summary, status_label
from .tools import prepare_path
from .url_router import classify_url
from .video_pack import build_video_pack
from .webpage_pack import build_webpage_pack


def build_latest_pack(watch: Path, outbox: Path) -> dict[str, Any]:
    source = _newest_file(watch, suffix=None)
    if source is None:
        raise FileNotFoundError(f"監看資料夾裡沒有檔案：{watch}")
    return build_analysis_pack(source=source, outbox=outbox)


def build_video_url_pack(url: str, outbox: Path) -> dict[str, Any]:
    return build_video_pack(url=url, outbox=outbox, download_audio=True)


def process_url(url: str, outbox: Path) -> dict[str, Any]:
    """自動判斷 URL 類型，YouTube 走影片流程，其他走網頁流程。"""
    url_type = classify_url(url)
    if url_type != "webpage":
        result = build_video_pack(url=url, outbox=outbox, download_audio=True, transcribe_audio=True)
        result["url_type"] = url_type
    else:
        result = build_webpage_pack(url=url, outbox=outbox)
        result["url_type"] = "webpage"
    return result


def local_ai_status() -> dict[str, Any]:
    return inspect_local_ai()


def test_local_summary(model: str = "") -> dict[str, Any]:
    selected = model or inspect_local_ai().get("selected_model") or RECOMMENDED_MODEL
    return test_summary(str(selected))


def convert_latest(watch: Path, outbox: Path, obsidian_inbox: Path) -> dict[str, Any]:
    source = _newest_file(watch, suffix=None)
    if source is None:
        raise FileNotFoundError(f"監看資料夾裡沒有檔案：{watch}")

    result = ConversionPipeline(
        PipelineConfig(outbox=outbox, obsidian_inbox=obsidian_inbox)
    ).process(source)
    return {
        "source": str(result.source),
        "output_path": str(result.output_path),
        "status": result.status,
        "summary_status": result.summary_status,
        "summary_label": status_label(result.summary_status),
    }


def import_all(outbox: Path, obsidian_inbox: Path) -> dict[str, Any]:
    files = sorted(path for path in outbox.glob("*.md") if path.is_file())
    packs = sorted(path for path in outbox.iterdir() if _is_importable_pack(path))
    imported: list[str] = []
    skipped: list[str] = []
    for path in [*files, *packs]:
        marker = _import_marker(path)
        if marker.exists():
            skipped.append(str(path))
            continue
        importer = import_pack_to_obsidian if path.is_dir() else import_to_obsidian
        imported.append(str(importer(path, obsidian_inbox)))
        marker.write_text(imported[-1], encoding="utf-8")  # 複製成功才標記，失敗下次會重試
    return {"count": len(imported), "imported": imported, "skipped": skipped}


def _import_marker(path: Path) -> Path:
    # 標記跟著分析包資料夾走，Clean outbox 搬去 archive 也不會遺失
    return path / ".imported" if path.is_dir() else path.with_name(f".{path.name}.imported")


def archive_processed_sources(watch: Path) -> dict[str, Any]:
    archive_dir = watch / "archive"
    files = sorted(path for path in watch.iterdir() if is_user_source_file(path))
    archived = [str(path.replace(unique_archive_path(archive_dir, path.name))) for path in files]
    return {"count": len(archived), "archived": archived}


def clean_outbox(outbox: Path) -> dict[str, Any]:
    archive_dir = outbox / "archive"
    packs = sorted(path for path in outbox.iterdir() if _is_cleanable_outbox_item(path))
    archived = [str(path.replace(unique_archive_path(archive_dir, path.name))) for path in packs]
    return {"count": len(archived), "archived": archived}


def refresh_latest(obsidian_inbox: Path, summarizer=None) -> dict[str, Any]:
    latest = _newest_file(obsidian_inbox, suffix=".md")
    if latest is None:
        raise FileNotFoundError(f"Obsidian 收件匣裡沒有 Markdown 檔：{obsidian_inbox}")

    summary_status, model = refresh_summary(latest, summarizer=summarizer)
    return {
        "path": str(latest),
        "summary_status": summary_status,
        "summary_label": status_label(summary_status),
        "model": model or "none",
    }


def _newest_file(folder: Path, suffix: str | None) -> Path | None:
    if not folder.exists():
        return None
    files = [
        path
        for path in folder.iterdir()
        if is_user_source_file(path) and (suffix is None or path.suffix.lower() == suffix)
    ]
    if not files:
        return None
    return max(files, key=lambda path: path.stat().st_mtime_ns)


def _is_importable_pack(path: Path) -> bool:
    return (
        path.is_dir()
        and not path.name.startswith(".")
        and path.name not in SYSTEM_FILE_NAMES
        and path.name != "DS_Store"
        and (path / "ask-codex.md").exists()
    )


def _is_cleanable_outbox_item(path: Path) -> bool:
    return (
        path.is_dir()
        and path.name != "archive"
        and not path.name.startswith(".")
        and (
            (path / "ask-codex.md").exists()
            or path.name in SYSTEM_FILE_NAMES
            or path.name == "DS_Store"
        )
    )


def unique_archive_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / filename
    if not candidate.exists():
        return candidate

    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2
    while True:
        candidate = directory / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="dietdrop")
    subparsers = parser.add_subparsers(dest="command", required=True)

    pack_parser = subparsers.add_parser("build-latest-pack")
    pack_parser.add_argument("--watch", required=True)
    pack_parser.add_argument("--outbox", required=True)

    video_parser = subparsers.add_parser("build-video-pack")
    video_parser.add_argument("--url", required=True)
    video_parser.add_argument("--outbox", required=True)

    url_parser = subparsers.add_parser("process-url", help="自動判斷 URL 類型，YouTube 走影片+逐字稿，其他走網頁擷取")
    url_parser.add_argument("--url", required=True)
    url_parser.add_argument("--outbox", required=True)

    convert_parser = subparsers.add_parser("convert-latest")
    convert_parser.add_argument("--watch", required=True)
    convert_parser.add_argument("--outbox", required=True)
    convert_parser.add_argument("--obsidian-inbox", required=True)

    import_parser = subparsers.add_parser("import-all")
    import_parser.add_argument("--outbox", required=True)
    import_parser.add_argument("--obsidian-inbox", required=True)

    archive_parser = subparsers.add_parser("archive-processed")
    archive_parser.add_argument("--watch", required=True)

    clean_parser = subparsers.add_parser("clean-outbox")
    clean_parser.add_argument("--outbox", required=True)

    audio_parser = subparsers.add_parser("clean-audio", help="把用過的音訊檔移到垃圾桶")
    audio_parser.add_argument("--outbox", required=True)
    audio_parser.add_argument("--days", type=int, required=True)

    refresh_parser = subparsers.add_parser("refresh-latest")
    refresh_parser.add_argument("--obsidian-inbox", required=True)

    subparsers.add_parser("local-ai-status")

    expand_parser = subparsers.add_parser("expand", help="把拖進來的東西攤成清單並標好種類")
    expand_parser.add_argument("inputs", nargs="*")

    process_parser = subparsers.add_parser("process", help="處理一個檔案或網址，自動判斷種類")
    process_parser.add_argument("--outbox", required=True)
    process_parser.add_argument("--summary", action="store_true", help="用本機 Ollama 產生逐段摘要")
    process_parser.add_argument("--model", default="")
    process_parser.add_argument("input")

    subparsers.add_parser("environment")
    subparsers.add_parser("ai-tools")
    connect_parser = subparsers.add_parser("connect-ai")
    connect_parser.add_argument("target")
    ask_parser = subparsers.add_parser("ask-ai")
    ask_parser.add_argument("target")
    ask_parser.add_argument("prompt")
    component_parser = subparsers.add_parser("install-component")
    component_parser.add_argument("component")

    install_model_parser = subparsers.add_parser("install-model")
    install_model_parser.add_argument("--model", default=RECOMMENDED_MODEL)

    test_summary_parser = subparsers.add_parser("test-local-summary")
    test_summary_parser.add_argument("--model", default="")

    args = parser.parse_args()
    prepare_path()
    try:
        if args.command == "build-latest-pack":
            result = build_latest_pack(watch=Path(args.watch), outbox=Path(args.outbox))
        elif args.command == "build-video-pack":
            result = build_video_url_pack(url=args.url, outbox=Path(args.outbox))
        elif args.command == "process-url":
            result = process_url(url=args.url, outbox=Path(args.outbox))
        elif args.command == "convert-latest":
            result = convert_latest(
                watch=Path(args.watch),
                outbox=Path(args.outbox),
                obsidian_inbox=Path(args.obsidian_inbox),
            )
        elif args.command == "import-all":
            result = import_all(outbox=Path(args.outbox), obsidian_inbox=Path(args.obsidian_inbox))
        elif args.command == "archive-processed":
            result = archive_processed_sources(watch=Path(args.watch))
        elif args.command == "clean-outbox":
            result = clean_outbox(outbox=Path(args.outbox))
        elif args.command == "clean-audio":
            result = clean_audio(outbox=Path(args.outbox), days=args.days)
        elif args.command == "local-ai-status":
            result = local_ai_status()
        elif args.command == "expand":
            result = expand_inputs(args.inputs)
        elif args.command == "process":
            summarizer = OllamaSummarizer(model=args.model) if args.summary else None
            result = process_input(args.input, Path(args.outbox), summarizer)
        elif args.command == "environment":
            result = environment_status()
        elif args.command == "ai-tools":
            result = ai_tools()
        elif args.command == "connect-ai":
            result = connect_ai(args.target)
        elif args.command == "ask-ai":
            result = ask_ai(args.target, args.prompt)
        elif args.command == "install-component":
            result = install_component(args.component)
        elif args.command == "install-model":
            result = install_model(args.model)
        elif args.command == "test-local-summary":
            result = test_local_summary(model=args.model)
        else:
            result = refresh_latest(obsidian_inbox=Path(args.obsidian_inbox))
        print(json.dumps(result, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
