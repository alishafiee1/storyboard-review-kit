# -*- coding: utf-8 -*-
"""Persian / Arabic text for Pillow, in pure Python (no libraqm, no arabic_reshaper, no python-bidi: nothing to install).
Pillow's basic layout draws characters left to right as they are stored, so two things are done here before drawing:
  1. shaping  - every letter is replaced by its isolated / initial / medial / final presentation form (U+FB50..FDFF, U+FE70..FEFF), lam+alef ligatures included;
                the forms are read from the Unicode database (unicodedata), so there is no table to keep.
  2. bidi     - a simplified UAX #9 for a right-to-left paragraph: Persian runs go right to left, Latin words and numbers keep their own left-to-right order,
                brackets are mirrored. The result is the VISUAL string: draw it left to right with any font that has the presentation forms (Vazirmatn has).
`visual(text)` is the one call; `shape` and `reorder` are the two steps (the tests check each)."""
import re, unicodedata

ZWNJ, ZWJ, TATWEEL = "‌", "‍", "ـ"
FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_NORMAL = {"ي": "ی", "ى": "ی", "ك": "ک"}  # Arabic yeh / kaf typed on an Arabic keyboard -> the Persian letters
_TRANSPARENT = {"NSM"}
_FORMS = {}      # base char -> {"isolated": ch, "final": ch, "initial": ch, "medial": ch}
_LIGA = {}       # (lam, alef variant) -> {"isolated": ch, "final": ch}
_MIRROR = {"(": ")", ")": "(", "[": "]", "]": "[", "{": "}", "}": "{", "<": ">", ">": "<", "«": "»", "»": "«"}


def _build():
    for cp in list(range(0xFB50, 0xFE00)) + list(range(0xFE70, 0xFF00)):
        d = unicodedata.decomposition(chr(cp)).split()
        if not d or d[0] not in ("<isolated>", "<final>", "<initial>", "<medial>"):
            continue
        base, form = [chr(int(x, 16)) for x in d[1:]], d[0][1:-1]
        if len(base) == 1:
            _FORMS.setdefault(base[0], {}).setdefault(form, chr(cp))
        elif len(base) == 2 and base[0] == "ل" and base[1] in "آأإا":  # lam + alef: the only ligature that is obligatory
            _LIGA.setdefault((base[0], base[1]), {}).setdefault(form, chr(cp))


_build()


def _joins_next(ch):
    """True when the letter connects to the letter after it (dual joining: it has an initial form)."""
    return ch == TATWEEL or ch == ZWJ or "initial" in _FORMS.get(ch, {})


def _joins_prev(ch):
    """True when the letter can connect to the letter before it (dual or right joining)."""
    return ch == TATWEEL or ch == ZWJ or "final" in _FORMS.get(ch, {})


def normalize(text):
    return "".join(_NORMAL.get(c, c) for c in text)


def persian_digits(text):
    """Latin digits -> Persian digits, except in a number that touches Latin letters (A320, MK3 stay as they are)."""
    def fix(m):
        return m.group(0).translate({48 + i: FA_DIGITS[i] for i in range(10)})
    return re.sub(r"(?<![A-Za-z0-9])(?<![A-Za-z][-_.])[0-9]+(?![A-Za-z0-9])", fix, text)


def has_rtl(text):
    return any(unicodedata.bidirectional(c) in ("R", "AL") for c in text)


def shape(text):
    """Logical text -> logical text where every Arabic-script letter is its presentation form. ZWNJ is kept (it only breaks the joining; reorder() drops it)."""
    s = normalize(text)
    out, n = [], len(s)
    i = 0

    def neighbour(j, step):
        while 0 <= j < n and unicodedata.bidirectional(s[j]) in _TRANSPARENT:
            j += step
        return s[j] if 0 <= j < n else ""
    while i < n:
        c = s[i]
        if unicodedata.bidirectional(c) in _TRANSPARENT:  # marks (kasra, fatha...) stay as they are
            out.append(c)
            i += 1
            continue
        prev = neighbour(i - 1, -1)
        joined_prev = bool(prev) and _joins_next(prev) and prev not in (ZWNJ,)
        if c == "ل" and i + 1 < n and (c, neighbour(i + 1, 1)) in _LIGA:  # lam + alef
            alef, k = neighbour(i + 1, 1), i + 1
            while s[k] != alef:
                k += 1
            forms = _LIGA[(c, alef)]
            out.append(forms.get("final" if joined_prev else "isolated") or forms["isolated"])
            i = k + 1
            continue
        forms = _FORMS.get(c)
        if not forms:
            out.append(c)
            i += 1
            continue
        nxt = neighbour(i + 1, 1)
        joined_next = _joins_next(c) and bool(nxt) and _joins_prev(nxt) and nxt != ZWNJ
        if joined_prev and joined_next:
            kind = "medial"
        elif joined_prev:
            kind = "final"
        elif joined_next:
            kind = "initial"
        else:
            kind = "isolated"
        out.append(forms.get(kind) or forms.get("isolated") or c)
        i += 1
    return "".join(out)


def _cls(c):
    b = unicodedata.bidirectional(c)
    if b in ("R", "AL"):
        return "R"
    if b == "L":
        return "L"
    if b in ("EN", "AN"):
        return "N"
    if b == "BN":
        return "B"
    if b == "NSM":
        return "M"
    return "W"  # spaces, punctuation, symbols


def reorder(text):
    """Logical text -> visual text for a right-to-left paragraph (base level 1). Controls such as ZWNJ are removed."""
    chars = [c for c in text if c not in (ZWNJ, ZWJ)]
    if not chars:
        return ""
    cls = [_cls(c) for c in chars]
    for i, k in enumerate(cls):  # marks follow the letter they sit on
        if k == "M":
            cls[i] = cls[i - 1] if i else "R"
    n = len(chars)
    for i in range(1, n - 1):  # 1,200  3.5  12:30  1/2 : a separator between two digits is part of the number
        if cls[i] == "W" and chars[i] in ",.:/" and cls[i - 1] == "N" and cls[i + 1] == "N":
            cls[i] = "N"
    i = 0
    while i < n:  # a digit run right after Latin letters (A320, MK3, Mk-3) belongs to the Latin word and keeps its left-to-right order
        if cls[i] != "N":
            i += 1
            continue
        j = i
        while j < n and cls[j] == "N":
            j += 1
        k = i - 1
        if k >= 0 and chars[k] in "-_.":
            k -= 1
        if k >= 0 and cls[k] == "L":
            for t in range(i, j):
                cls[t] = "L"
        i = j
    lvl = [None] * n
    i = 0
    while i < n:  # neutrals: between two runs of the same direction they join it, else they take the paragraph direction (right to left)
        if cls[i] != "W":
            i += 1
            continue
        j = i
        while j < n and cls[j] == "W":
            j += 1
        left = cls[i - 1] if i else "R"
        right = cls[j] if j < n else "R"
        left, right = ("R" if left == "N" else left), ("R" if right == "N" else right)
        k = left if left == right else "R"
        for t in range(i, j):
            cls[t] = k
        i = j
    for i, k in enumerate(cls):  # levels in an RTL paragraph: letters 1, Latin and digits 2
        lvl[i] = 1 if k == "R" else 2
    out = list(chars)
    for i, c in enumerate(chars):
        if lvl[i] % 2 == 1 and c in _MIRROR:
            out[i] = _MIRROR[c]
    order = list(range(n))
    for level in range(max(lvl), 0, -1):  # L2: reverse every run at this level or higher, from the highest level down to 1
        i = 0
        while i < n:
            if lvl[order[i]] >= level:
                j = i
                while j < n and lvl[order[j]] >= level:
                    j += 1
                order[i:j] = order[i:j][::-1]
                i = j
            else:
                i += 1
    return "".join(out[k] for k in order)


def visual(text, digits="keep"):
    """The one call: logical Persian/mixed text -> the string to draw left to right. Text with no right-to-left letter is returned as it is (Latin titles are not reversed)."""
    text = text or ""
    if not has_rtl(text):
        return text
    if digits == "persian":
        text = persian_digits(text)
    return reorder(shape(text))


def wrap(text, width_of, max_w):
    """Split LOGICAL text into lines that each fit `max_w` pixels (width_of(visual string) -> pixels). Breaks at spaces only; a single long word stays whole."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and width_of(visual(t)) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines or [""]
