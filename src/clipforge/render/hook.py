"""Hook title card rendering."""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config import FONT_PATH

STOPWORDS = {"the", "a", "an", "and", "or", "but", "to", "of", "in", "on", "for", "with", "is", "was"}


def _font(size: int) -> ImageFont.FreeTypeFont:
    if not FONT_PATH.exists():
        raise FileNotFoundError(f"font missing: {FONT_PATH}")
    return ImageFont.truetype(str(FONT_PATH), size=size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        width = draw.textbbox((0, 0), trial, font=font, stroke_width=6)[2]
        if current and width > max_width:
            lines.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(" ".join(current))
    if len(lines) > 2:
        lines = lines[:2]
        lines[-1] = lines[-1].rstrip(".,!?:;") + "…"
    return lines


def _highlight_word(text: str) -> str:
    words = re.findall(r"[A-Za-z0-9$%'’\-]+", text)
    for word in words:
        lower = word.lower()
        if lower in STOPWORDS:
            continue
        if any(ch.isdigit() for ch in word) or len(word) >= 6:
            return word
    return words[0] if words else ""


def make_hook(
    text: str,
    output: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    font_size: int = 84,
    top_margin: int | None = None,
) -> Path:
    text = " ".join(text.split()).strip()
    if not text:
        raise ValueError("hook text is empty")
    top = top_margin if top_margin is not None else round(height * 0.13)
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    size = font_size
    font = _font(size)
    max_width = int(width * 0.86)
    lines = _wrap(draw, text, font, max_width)
    # shrink if the longest line is too wide
    while lines and max(
        draw.textbbox((0, 0), line, font=font, stroke_width=6)[2] for line in lines
    ) > max_width and size > 48:
        size -= 4
        font = _font(size)
        lines = _wrap(draw, text, font, max_width)

    highlight = _highlight_word(text)
    line_height = int(size * 1.16)
    y = top
    for line in lines:
        words = line.split()
        space = draw.textlength(" ", font=font)
        widths = [draw.textlength(word, font=font) for word in words]
        total = sum(widths) + space * max(0, len(words) - 1)
        x = (width - total) / 2
        for word, word_width in zip(words, widths, strict=False):
            color = (255, 212, 0, 255) if word.strip(".,!?:;").lower() == highlight.lower() else (255, 255, 255, 255)
            draw.text(
                (x, y),
                word,
                font=font,
                fill=color,
                stroke_width=6,
                stroke_fill=(0, 0, 0, 255),
            )
            x += word_width + space
        y += line_height
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output)
    return output
