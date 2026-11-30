"""Word-timed ASS captions (Python port of MIT ffmpeg-word-captions).

Original: https://github.com/CosLynxAI/ffmpeg-word-captions (MIT, Copyright (c) 2026 Coslynx).
This port keeps the line-breaking and ASS style logic, adapted for AutoClipping Tool.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ..config import CaptionConfig

FUNCTION_WORD = re.compile(
    r"^(and|or|but|nor|so|the|a|an|of|to|in|on|at|for|with|between|from|by|as|that|its|their|than|"
    r"into|onto|about|over|under|through|across|after|before|within|without|your|my|our|his|her|"
    r"this|these|those|every|each)$",
    re.IGNORECASE,
)
STYLES = ("karaoke", "highlight", "reveal", "pop")


def chunks(
    words: list[dict[str, Any]],
    *,
    max_words: int = 7,
    max_chars: int = 32,
    pause: float = 0.45,
) -> list[list[dict[str, Any]]]:
    """Group words into caption lines the way a subtitler would."""
    max_words = max_words or 7
    max_chars = max_chars or 32
    out: list[list[dict[str, Any]]] = []
    for_length: set[int] = set()
    cur: list[dict[str, Any]] = []

    def flush(long: bool = False) -> None:
        nonlocal cur
        if cur:
            out.append(cur)
            if long:
                for_length.add(id(cur))
            cur = []

    for word in words:
        prev = cur[-1] if cur else None
        chars = sum(len(str(x["word"])) + 1 for x in cur) + len(str(word["word"]))
        if prev and (
            float(word["start"]) - float(prev["end"]) > pause
            or re.search(r"[.!?;:]$", str(prev["word"]))
            or (str(prev["word"]).endswith(",") and len(cur) >= 3)
        ):
            flush()
        elif prev and (len(cur) >= max_words or chars > max_chars):
            carry: list[dict[str, Any]] = []
            while len(cur) > 2 and len(carry) < 2 and FUNCTION_WORD.match(str(cur[-1]["word"])):
                carry.insert(0, cur.pop())
            flush(long=True)
            cur.extend(carry)
        cur.append(word)
    flush()

    for index in range(1, len(out)):
        if len(out[index]) > 2 or id(out[index - 1]) not in for_length:
            continue
        both = out[index - 1] + out[index]
        if len(both) < 4:
            continue

        def ok(cut: int, both=both) -> bool:
            return not FUNCTION_WORD.match(str(both[cut - 1]["word"]))

        mid = (len(both) + 1) // 2
        cut = mid
        while cut > 2 and not ok(cut):
            cut -= 1
        if not ok(cut):
            cut = mid
            while cut < len(both) - 1 and not ok(cut):
                cut += 1
        out[index - 1 : index + 1] = [both[:cut], both[cut:]]
    return out


def ass_color(value: str) -> str:
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})([0-9a-fA-F]{2})?", value.strip())
    if not match:
        raise ValueError(f"not a colour: {value} (use #rrggbb or #rrggbbaa)")
    rgb = match.group(1)
    r, g, b = rgb[0:2], rgb[2:4], rgb[4:6]
    alpha = int(match.group(2) or "ff", 16)
    transparency = 255 - alpha
    return f"&H{transparency:02X}{b}{g}{r}".upper()


def stamp(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def _clean_word(value: str) -> str:
    return re.sub(r"[{}\\]", "", str(value))


def build_ass(
    words: list[dict[str, Any]],
    *,
    style: str = "karaoke",
    width: int = 1080,
    height: int = 1920,
    font: str | None = "Anton",
    size: int | None = None,
    color: str = "#ffffff",
    highlight: str = "#ffd400",
    outline: str = "#000000",
    outline_width: int | None = None,
    box: bool = False,
    position: str = "bottom",
    uppercase: bool = False,
    max_words: int = 7,
    max_chars: int = 28,
    linger: float = 0.4,
) -> str:
    if style not in STYLES:
        raise ValueError(f"style takes {', '.join(STYLES)}")
    width = width or 1080
    height = height or 1920
    short = min(width, height)
    size = round(size or short * (0.11 if style == "pop" else 0.07))
    align = {"bottom": 2, "middle": 5, "top": 8}[position]
    base = ass_color(color)
    hi = ass_color(highlight)
    line = ass_color(outline)
    ow = outline_width if outline_width is not None else max(2, round(size * 0.08))
    upper = uppercase

    def text(value: str) -> str:
        return _clean_word(value.upper() if upper else value)

    primary, secondary = (
        (hi, base) if style == "karaoke" else (base, "&HFF000000") if style == "reveal" else (base, base)
    )
    head = [
        "[Script Info]",
        "; Port of ffmpeg-word-captions (MIT)",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: None",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Word,{font or 'Anton'},{size},{primary},{secondary},{line},"
        f"{line if box else '&H80000000'},{-1 if font else 0},0,0,0,100,100,0,0,"
        f"{3 if box else 1},{round(size * 0.18) if box else ow},"
        f"{0 if box or style == 'reveal' else max(1, round(size * 0.04))},"
        f"{align},{round(width * 0.08)},{round(width * 0.08)},{round(height * (0 if align == 5 else 0.12))},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    events: list[str] = []

    def ev(start: float, end: float, body: str) -> None:
        if end - start >= 0.02:
            events.append(f"Dialogue: 0,{stamp(start)},{stamp(end)},Word,,0,0,0,,{body}")

    groups = (
        [[word] for word in words]
        if style == "pop"
        else chunks(
            words,
            max_words=max_words,
            max_chars=max_chars or (42 if width > height else 28),
        )
    )
    for index, group in enumerate(groups):
        next_start = groups[index + 1][0]["start"] if index + 1 < len(groups) else float("inf")
        start = float(group[0]["start"])
        end = min(float(next_start), float(group[-1]["end"]) + linger)
        if style in ("karaoke", "reveal"):
            tag = "kf" if style == "karaoke" else "ko"
            body = " ".join(
                f"{{\\{tag}{max(1, round(((float(group[i + 1]['start']) if i + 1 < len(group) else float(w['end'])) - float(w['start'])) * 100))}}}"
                f"{text(str(w['word']))}"
                for i, w in enumerate(group)
            )
            ev(start, end, body)
        elif style == "highlight":
            for i, word in enumerate(group):
                body = " ".join(
                    f"{{\\1c{hi}\\fscx112\\fscy112}}{text(str(x['word']))}{{\\1c{base}\\fscx100\\fscy100}}"
                    if j == i
                    else text(str(x["word"]))
                    for j, x in enumerate(group)
                )
                ev(
                    start if i == 0 else float(word["start"]),
                    float(group[i + 1]["start"]) if i + 1 < len(group) else end,
                    body,
                )
        else:
            word = group[0]
            ev(
                start,
                end,
                f"{{\\fscx70\\fscy70\\t(0,90,\\fscx112\\fscy112)\\t(90,170,\\fscx100\\fscy100)}}"
                f"{text(str(word['word']))}",
            )

    return "\n".join(head + events) + "\n"


def words_for_clip(words: list[dict[str, Any]], start: float, end: float) -> list[dict[str, Any]]:
    result = []
    for word in words:
        w_start = float(word["start"])
        w_end = float(word["end"])
        if w_end <= start or w_start >= end:
            continue
        result.append(
            {
                "word": str(word["word"]),
                "start": max(0.0, w_start - start),
                "end": min(end - start, w_end - start),
            }
        )
    return result


def write_ass(
    words: list[dict[str, Any]],
    path: Path,
    config: CaptionConfig,
    *,
    width: int,
    height: int,
    style: str | None = None,
    position: str | None = None,
    font_size: int | None = None,
) -> Path:
    ass = build_ass(
        words,
        style=style or config.style,
        width=width,
        height=height,
        font=config.font,
        size=font_size or config.font_size,
        color="#ffffff",
        highlight=config.highlight,
        outline=config.outline,
        outline_width=config.outline_width,
        position=position or config.position,
        uppercase=config.uppercase,
        max_words=config.max_words,
        max_chars=config.max_chars,
        linger=config.linger,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(ass, encoding="utf-8")
    return path
