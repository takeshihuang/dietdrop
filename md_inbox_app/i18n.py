"""輸出語言設定。介面把語言放進環境變數 MARKDOWN_INBOX_LANG，這裡負責挑對應的文字。

分析包裡的提示詞有繁體中文和英文兩套；其他語言用英文提示詞，再要求 AI 用該語言回答。
"""
from __future__ import annotations

import os


DEFAULT_LANG = "zh-Hant"
LANGUAGE_NAMES = {
    "zh-Hant": "繁體中文",
    "zh-Hans": "Simplified Chinese (简体中文)",
    "en": "English",
    "ja": "Japanese (日本語)",
    "ko": "Korean (한국어)",
}
# 字幕語言優先順序；沒列到的語言會落到影片原始語言，再落到英文
SUBTITLE_PRIORITY = {
    "zh-Hant": ("zh-TW", "zh-Hant", "zh-HK", "zh-Hans", "zh-CN", "zh", "en"),
    "zh-Hans": ("zh-Hans", "zh-CN", "zh", "zh-Hant", "zh-TW", "en"),
    "en": ("en", "en-US", "en-GB"),
    "ja": ("ja",),
    "ko": ("ko",),
}
OCR_LANGUAGES = {
    "zh-Hant": ["zh-Hant", "zh-Hans", "en-US", "ja-JP"],
    "zh-Hans": ["zh-Hans", "zh-Hant", "en-US", "ja-JP"],
    "en": ["en-US"],
    "ja": ["ja-JP", "en-US"],
    "ko": ["ko-KR", "en-US"],
}


def current_lang() -> str:
    lang = os.environ.get("MARKDOWN_INBOX_LANG", DEFAULT_LANG)
    return lang if lang in LANGUAGE_NAMES else "en"


def is_zh_hant() -> bool:
    return current_lang() == "zh-Hant"


def language_name() -> str:
    return LANGUAGE_NAMES[current_lang()]


def t(zh_hant: str, english: str) -> str:
    return zh_hant if is_zh_hant() else english
