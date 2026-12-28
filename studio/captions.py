"""Everything drawn on top of the footage, as one ASS subtitle file.

Layout keeps clear of the Shorts interface: nothing below y=1450 and captions
stay narrow enough to miss the buttons on the right.
"""
from __future__ import annotations

from functools import lru_cache

from PIL import ImageFont

from . import config

WHITE, YELLOW, GREY = "&H00FFFFFF", "&H0000D7FF", "&H00B4B4B4"
RANK_COLOURS = {1: "&H0000D7FF", 2: "&H00E0E0E0", 3: "&H00327FE0"}  # gold, silver, bronze

TITLE_Y, LIST_Y, LIST_X = 130, 450, 60
REVEAL_Y, CAPTION_Y = 1070, 1240
QUESTION_Y, OPTIONS_Y, OPTION_STEP, BAR_Y = 420, 850, 150, 1330
GREEN = "&H005FDC3C"
CLIP_TEXT_Y = 420
TITLE_SIZE, LIST_SIZE, CAPTION_SIZE = 128, 86, 124
TEXT_WIDTH = 880

HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {config.WIDTH}
PlayResY: {config.HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Title,Anton,{TITLE_SIZE},{WHITE},{WHITE},&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,6,3,8,60,60,0,1
Style: List,Anton,{LIST_SIZE},{WHITE},{WHITE},&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,5,2,4,60,60,0,1
Style: Reveal,Anton,150,{WHITE},{WHITE},&H00000000,&H80000000,0,0,0,0,100,100,1,0,1,8,4,5,60,60,0,1
Style: Caption,Montserrat Black,{CAPTION_SIZE},{WHITE},{WHITE},&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,8,3,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _time(seconds: float) -> str:
    total = max(0, round(seconds * 100))
    return f"{total // 360000}:{total // 6000 % 60:02d}:{total // 100 % 60:02d}.{total % 100:02d}"


def _clean(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ").strip()


@lru_cache(maxsize=None)
def _face(font: str) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(config.FONTS_DIR / font), 200)


def _width(text: str, font: str, size: int) -> float:
    # ASS sizes mean line height, not em size, so convert before measuring
    face = _face(font)
    return face.getlength(text) / sum(face.getmetrics()) * size


def fit(text: str, font: str, size: int, width: int = TEXT_WIDTH) -> int:
    """Largest size up to `size` at which the text fits on one line."""
    actual = _width(text, font, size)
    return size if actual <= width else max(8, int(size * width / actual))


def wrap(text: str, font: str, size: int, width: int = TEXT_WIDTH) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and _width(f"{lines[-1]} {word}", font, size) <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def group_words(words: list, most: int = 3) -> list[list]:
    """Short caption groups, broken at pauses and at what fits on a line."""
    groups: list[list] = []
    for word in words:
        group = groups[-1] if groups else None
        if (
            group is None
            or len(group) >= most
            or word.start - group[-1].end > 0.25
            or _width(" ".join(w.text for w in [*group, word]).upper(),
                      "Montserrat-Black.ttf", CAPTION_SIZE) > TEXT_WIDTH
        ):
            groups.append([word])
        else:
            group.append(word)
    return groups


def shrink(text: str, font: str, size: int, most_lines: int, width: int) -> tuple[int, list[str]]:
    """Wrap text at the largest size that needs no more than `most_lines`."""
    lines = wrap(text, font, size, width)
    while len(lines) > most_lines and size > 50:
        size -= 6
        lines = wrap(text, font, size, width)
    return size, lines


def _line(start: float, end: float, style: str, text: str, layer: int = 1) -> str:
    return f"Dialogue: {layer},{_time(start)},{_time(end)},{style},,0,0,0,,{text}"


def _title(title: str, total: float) -> str:
    """The title stays on screen throughout."""
    size, lines = shrink(_clean(title).upper(), "Anton-Regular.ttf", TITLE_SIZE, 2, 960)
    return _line(0, total, "Title",
                 rf"{{\pos({config.WIDTH // 2},{TITLE_Y})\fs{size}}}" + r"\N".join(lines))


def build_clips(title: str, lines: list[tuple[float, float, str]], total: float, top: int = CLIP_TEXT_Y) -> str:
    """Overlay for a clip video: each (start, end, text) joke sits under the title, or lower at `top`."""
    events = [_title(title, total)]
    for start, end, text in lines:
        if text:
            size, wrapped = shrink(_clean(text), "Montserrat-Black.ttf", 84, 3, TEXT_WIDTH)
            pop = r"\fscx85\fscy85\t(0,120,\fscx100\fscy100)"
            events.append(_line(start, end, "Caption",
                                rf"{{\an8\pos({config.WIDTH // 2},{top})\fs{size}{pop}}}"
                                + r"\N".join(wrapped), 3))
    return HEADER + "\n".join(events) + "\n"


def _quiz(segment) -> list[str]:
    """The question, its options and a bar that runs out; then only the right one stays lit."""
    item, middle, (asked, told) = segment.item, config.WIDTH // 2, segment.think
    size, lines = shrink(_clean(item.narration), "Montserrat-Black.ttf", 92, 4, 920)
    events = [_line(segment.start, segment.end, "Caption",
                    rf"{{\an8\pos({middle},{QUESTION_Y})\fs{size}}}" + r"\N".join(lines), 3)]
    size = min(fit(f"{o}  B", "Anton-Regular.ttf", 130, 820) for o in item.options)
    for n, option in enumerate(item.options):
        at = rf"\pos({middle},{OPTIONS_Y + n * OPTION_STEP})\fs{size}"
        text = rf"{{\c{YELLOW}}}{'ABC'[n]}  {{\c%s}}{_clean(option).upper()}"
        events.append(_line(segment.start, told, "Reveal", rf"{{{at}}}" + text % WHITE, 3))
        right = rf"{at}\t(0,150,\fscx115\fscy115)" if option == item.name else rf"{at}\alpha&HA0&"
        events.append(_line(told, segment.end, "Reveal",
                            rf"{{{right}}}" + text % (GREEN if option == item.name else GREY), 3))
    events.append(_line(asked, told, "Caption", rf"{{\an7\pos(140,{BAR_Y})\bord4\c{YELLOW}"
                        rf"\t(0,{round((told - asked) * 1000)},\fscx0)\p1}}m 0 0 l 800 0 800 34 0 34{{\p0}}", 3))
    return events


def build(title: str, segments: list, total: float, kind: str = "ranking") -> str:
    """`segments` are pipeline.Segment objects with absolute times."""
    if kind == "captions":
        return build_clips(title, [(s.start, s.end, s.item.narration) for s in segments if s.item], total,
                           CAPTION_Y - 80)  # animals fill the middle, so keep off their faces
    events: list[str] = [_title(title, total)]

    def add(start: float, end: float, style: str, text: str, layer: int = 1) -> None:
        if end > start:
            events.append(_line(start, end, style, text, layer))

    # The ranking list: numbers from the start, names as they are revealed
    items = [s for s in segments if s.item and s.item.rank]
    step = min(94, 480 // max(1, len(items)))
    for segment in items:
        rank, name = segment.item.rank, _clean(segment.item.name).upper()
        position = rf"\pos({LIST_X},{LIST_Y + (rank - 1) * step})"
        colour = RANK_COLOURS.get(rank, WHITE)
        add(0, segment.start, "List", rf"{{{position}\c{GREY}\alpha&H50&}}{rank}.")
        font_size = fit(f"{rank}. {name}", "Anton-Regular.ttf", LIST_SIZE, 740)
        body = rf"{{\c{colour}}}{rank}. {{\c%s}}{name}"
        shown = segment.intro_end
        add(segment.start, shown, "List", rf"{{{position}\c{colour}}}{rank}.")
        add(shown, segment.end, "List",
            rf"{{{position}\fs{font_size}\fscx125\fscy125\t(0,180,\fscx108\fscy108)}}" + body % YELLOW)
        add(segment.end, total, "List", rf"{{{position}\fs{font_size}}}" + body % WHITE)

        # Big reveal card while the narrator says "Number 3, ..."
        pop = r"\fscx60\fscy60\t(0,120,\fscx108\fscy108)\t(120,200,\fscx100\fscy100)"
        middle = config.WIDTH // 2
        add(segment.start, shown, "Reveal",
            rf"{{\pos({middle},{REVEAL_Y})\fs400\c{colour}{pop}}}#{rank}", 2)
        add(segment.start, shown, "Reveal",
            rf"{{\pos({middle},{REVEAL_Y + 270})\fs{fit(name, 'Anton-Regular.ttf', 190)}{pop}}}{name}", 2)

    # Word-by-word captions with the spoken word highlighted
    for segment in segments:
        if segment.think:
            events += _quiz(segment)
            continue
        groups = group_words(segment.caption_words)
        for g, group in enumerate(groups):
            group_end = min(group[-1].end + 0.35, segment.end)
            if g + 1 < len(groups):
                group_end = min(group_end, groups[g + 1][0].start)
            texts = [_clean(w.text).upper() for w in group]
            size = fit(" ".join(texts), "Montserrat-Black.ttf", CAPTION_SIZE)
            for i, word in enumerate(group):
                end = group[i + 1].start if i + 1 < len(group) else group_end
                line = " ".join(
                    rf"{{\c{YELLOW}}}{t}{{\c{WHITE}}}" if j == i else t for j, t in enumerate(texts)
                )
                pop = r"\fscx88\fscy88\t(0,90,\fscx100\fscy100)" if i == 0 else ""
                add(word.start, end, "Caption",
                    rf"{{\pos({config.WIDTH // 2},{CAPTION_Y})\fs{size}{pop}}}{line}", 3)
    return HEADER + "\n".join(events) + "\n"
