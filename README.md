# Spellchecker for Ulauncher (LanguageTool Public API)

This extension spellchecks text using the public no-key LanguageTool API and copies corrected text to clipboard.

## Features

- Keyword: `spell`
- Spellchecks a word or a multi-word phrase
- Uses public LanguageTool API (no API key)
- Supports language selection in extension settings:
  - `en-US` (default)
  - `ru-RU`
- Copies corrected text to clipboard on `Enter`

## Install

1. Place this directory into Ulauncher extensions folder:

```bash
~/.local/share/ulauncher/extensions/com.github.neymanroman.spellchecker
```

or install from your extension repo once published.

2. Ensure internet access is available (requests are sent to `https://api.languagetool.org/v2/check`).

## Usage

1. Open Ulauncher.
2. Type:

```text
spell recieve message
```

3. Press `Enter` on the result to copy corrected text to clipboard.
4. If you run only `spell` (without arguments), the extension uses current clipboard text as input.

## Public API Limits

LanguageTool public endpoint is free but rate-limited and has usage constraints.
Typical guidance is about 20 requests/minute per IP and text-size limits.
For heavy usage, consider self-hosted or paid API.

## Development and Debugging

Run Ulauncher in debug mode:

```bash
ulauncher --no-extensions --dev -v
```

Then install/enable this extension and inspect logs for runtime issues.
