"""Ulauncher extension: LanguageTool-powered spellchecker with clipboard copy."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ulauncher.api.client.EventListener import EventListener
from ulauncher.api.client.Extension import Extension
from ulauncher.api.shared.action.ActionList import ActionList
from ulauncher.api.shared.action.CopyToClipboardAction import CopyToClipboardAction
from ulauncher.api.shared.action.DoNothingAction import DoNothingAction
from ulauncher.api.shared.action.HideWindowAction import HideWindowAction
from ulauncher.api.shared.action.RenderResultListAction import RenderResultListAction
from ulauncher.api.shared.event import KeywordQueryEvent
from ulauncher.api.shared.item.ExtensionResultItem import ExtensionResultItem

ICON_PATH = "images/icon.png"
DEFAULT_LANGUAGE = "en-US"
LANGUAGE_CONFIG: Dict[str, Dict[str, str]] = {
    "en-US": {"display": "English (US)", "lt_code": "en-US"},
    "ru-RU": {"display": "Russian", "lt_code": "ru-RU"},
    # Backward compatibility if user previously saved underscore values.
    "en_US": {"display": "English (US)", "lt_code": "en-US"},
    "ru_RU": {"display": "Russian", "lt_code": "ru-RU"},
}
LANGUAGETOOL_URL = "https://api.languagetool.org/v2/check"
REQUEST_TIMEOUT_SECONDS = 4


class SpellcheckerError(Exception):
    """Base error for extension-specific failures."""


class LanguageToolRequestError(SpellcheckerError):
    """Raised when request to LanguageTool fails."""


class LanguageToolResponseError(SpellcheckerError):
    """Raised when LanguageTool response has unexpected shape."""


def resolve_language(preferences: Dict[str, str]) -> Tuple[str, str, str, bool]:
    selected = preferences.get("language", DEFAULT_LANGUAGE)
    if selected not in LANGUAGE_CONFIG:
        selected = DEFAULT_LANGUAGE
        fallback_used = True
    else:
        fallback_used = False

    language_cfg = LANGUAGE_CONFIG[selected]
    return selected, language_cfg["display"], language_cfg["lt_code"], fallback_used


def read_clipboard_text() -> str:
    gtk_text = read_clipboard_text_via_gtk()
    if gtk_text:
        return gtk_text

    commands = [
        ["wl-paste", "-n"],
        ["xclip", "-selection", "clipboard", "-o"],
        ["xsel", "--clipboard", "--output"],
    ]
    for command in commands:
        if shutil.which(command[0]) is None:
            continue
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=1,
            )
        except Exception:
            continue

        if result.returncode == 0 and result.stdout:
            return result.stdout

    return ""


def read_clipboard_text_via_gtk() -> Optional[str]:
    try:
        from gi.repository import Gdk
        from gi.repository import Gtk
    except Exception:
        return None

    try:
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        text = clipboard.wait_for_text()
    except Exception:
        return None

    if isinstance(text, str) and text:
        return text
    return None


def fetch_languagetool_matches(text: str, language_code: str) -> List[Dict]:
    payload = urlencode({"language": language_code, "text": text}).encode("utf-8")
    request = Request(
        LANGUAGETOOL_URL,
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "ulauncher-spellchecker/1.1",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            raw_body = response.read().decode("utf-8")
    except HTTPError as exc:
        raise LanguageToolRequestError(
            f"LanguageTool returned HTTP {exc.code}"
        ) from exc
    except URLError as exc:
        raise LanguageToolRequestError("Could not reach LanguageTool API") from exc
    except TimeoutError as exc:
        raise LanguageToolRequestError("LanguageTool request timed out") from exc

    try:
        decoded = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise LanguageToolResponseError("Invalid response from LanguageTool") from exc

    matches = decoded.get("matches")
    if not isinstance(matches, list):
        raise LanguageToolResponseError("LanguageTool response has no matches list")

    return matches


def collect_replacements(matches: List[Dict], text_length: int) -> List[Tuple[int, int, str]]:
    replacements: List[Tuple[int, int, str]] = []
    last_end = -1

    # Use non-overlapping matches from left to right, then apply in reverse order.
    sorted_matches = sorted(
        matches,
        key=lambda match: (
            int(match.get("offset", -1)),
            -int(match.get("length", 0)),
        ),
    )
    for match in sorted_matches:
        offset = match.get("offset")
        length = match.get("length")
        suggestions = match.get("replacements")

        if not isinstance(offset, int) or not isinstance(length, int):
            continue
        if length <= 0:
            continue

        end_offset = offset + length
        if offset < 0 or end_offset > text_length:
            continue
        if offset < last_end:
            continue

        if not isinstance(suggestions, list) or not suggestions:
            continue
        first_suggestion = suggestions[0]
        if not isinstance(first_suggestion, dict):
            continue

        value = first_suggestion.get("value")
        if not isinstance(value, str) or not value:
            continue

        replacements.append((offset, length, value))
        last_end = end_offset

    return replacements


def correct_phrase(text: str, language_code: str) -> Tuple[str, int]:
    matches = fetch_languagetool_matches(text, language_code)
    replacements = collect_replacements(matches, len(text))
    corrected = text

    for offset, length, value in reversed(replacements):
        corrected = corrected[:offset] + value + corrected[offset + length :]

    return corrected, len(replacements)


def usage_item() -> ExtensionResultItem:
    return ExtensionResultItem(
        icon=ICON_PATH,
        name="Type text to spellcheck",
        description="Example: spell recieve message. Or run spell with text in clipboard.",
        on_enter=DoNothingAction(),
    )


def error_item(title: str, description: str) -> ExtensionResultItem:
    return ExtensionResultItem(
        icon=ICON_PATH,
        name=title,
        description=description,
        on_enter=DoNothingAction(),
    )


class SpellKeywordListener(EventListener):
    def on_event(self, event: KeywordQueryEvent, extension: Extension):
        query = (event.get_argument() or "").strip()
        used_clipboard = False
        if not query:
            query = read_clipboard_text().strip()
            if not query:
                return RenderResultListAction([usage_item()])
            used_clipboard = True

        language, language_display, lt_language_code, fallback_used = resolve_language(
            extension.preferences
        )

        try:
            corrected, num_replacements = correct_phrase(query, lt_language_code)
        except LanguageToolRequestError:
            return RenderResultListAction(
                [
                    error_item(
                        "LanguageTool API unavailable",
                        "Check internet connection or try again in a few seconds",
                    )
                ]
            )
        except LanguageToolResponseError:
            return RenderResultListAction(
                [
                    error_item(
                        "Unexpected API response",
                        "LanguageTool response format changed. Check extension logs.",
                    )
                ]
            )

        if num_replacements == 0:
            description = f"No changes needed ({language_display}). Press Enter to copy."
        else:
            description = (
                f"{num_replacements} change(s) suggested ({language_display}). "
                "Press Enter to copy."
            )

        if fallback_used:
            description = (
                f"Unknown language in settings, using {DEFAULT_LANGUAGE}. {description}"
            )
        if used_clipboard:
            description = f"Input source: clipboard. {description}"

        item = ExtensionResultItem(
            icon=ICON_PATH,
            name=corrected,
            description=description,
            on_enter=ActionList(
                [CopyToClipboardAction(corrected), HideWindowAction()]
            ),
        )

        return RenderResultListAction([item])


class SpellcheckerExtension(Extension):
    def __init__(self):
        super().__init__()
        self.subscribe(KeywordQueryEvent, SpellKeywordListener())


if __name__ == "__main__":
    SpellcheckerExtension().run()
