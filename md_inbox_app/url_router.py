from __future__ import annotations

from urllib.parse import urlparse


YOUTUBE_HOSTS = {"youtube.com", "youtu.be"}
# yt-dlp 不用登入就常能抓的影片網站；其他網站一律當一般網頁處理
VIDEO_HOSTS = {"vimeo.com", "bilibili.com", "b23.tv", "dailymotion.com", "tiktok.com", "twitch.tv"}


def _host_matches(url: str, hosts: set[str]) -> bool:
    try:
        host = (urlparse(url.strip()).hostname or "").lower()
    except ValueError:
        return False
    return any(host == known or host.endswith(f".{known}") for known in hosts)


def is_youtube_url(url: str) -> bool:
    """判斷是否為 YouTube URL。"""
    return _host_matches(url, YOUTUBE_HOSTS)


def classify_url(url: str) -> str:
    """
    回傳 URL 的類型：
    - 'youtube'  → YouTube 影片，走字幕／轉錄流程
    - 'video'    → 其他影片網站，走同一套流程
    - 'webpage'  → 一般網頁，用 MarkItDown 抓文字
    """
    if is_youtube_url(url):
        return "youtube"
    return "video" if _host_matches(url, VIDEO_HOSTS) else "webpage"
