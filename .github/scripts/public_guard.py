#!/usr/bin/env python3
"""Public-site guard: stops the GitHub Pages deploy when docs/ holds anything beyond the free landing page.

The owner's rule (Oct 29, 2026): the data set is proprietary. The public site is a landing page with the
legal and sources pages only. Records, data files and pictures of the members' app stay behind sign-in.

    python3 .github/scripts/public_guard.py docs        exit 0 = safe to publish, exit 1 = blocked

Every file must be on the allowlist below. A new file fails until the owner agrees and it is added here.
Each allowlisted picture is pinned by its SHA-256, so a swapped picture is blocked; a new or changed picture needs
its new hash added here. A page or style sheet may embed at most 2,048 bytes of data: URIs in total, so an embedded
picture or screenshot is blocked. The record markers are the site check's own list, RECORD_MARKERS in
.github/qa/live_site_check.js, read here as text (never run); when that list cannot be read, or the site check uses it
anywhere but its one for-of loop, nothing is published.
This guard has no notion of sites, so no sites.json allow_markers exception applies here.
"""
import hashlib, html, os, re, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "docs"
MARKER_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "qa", "live_site_check.js")
ALLOWED = {  # path under docs/ -> what it is
    "index.html": "landing page",
    "get-the-app.html": "how to get the members' app",
    "sources.html": "list of archives and books cited (no records)",
    "contact.html": "legal", "copyright.html": "legal", "disclaimer.html": "legal",
    "privacy.html": "legal", "terms.html": "legal",
    "styles.css": "style", "legal.css": "style",
    "market-mojo-64.png": "company logo", "market-mojo-128.png": "company logo", "market-mojo-256.png": "company logo",
    "img/emblem.svg": "app emblem",
}
PINNED = {  # every allowlisted picture -> SHA-256 of the file the owner agreed to
    "market-mojo-64.png": "58ec791c3ce735814430bc214df20c5abbee597837aa4034d126ff46fa0c1ad6",
    "market-mojo-128.png": "5b71b3873f7567984b1735081844292e76de4e917d9c139d0ecc47aca4553d47",
    "market-mojo-256.png": "f2603e6d956ba5f51bebf6475cfae390d96082523787de4cf44ae98c6be27d79",
    "img/emblem.svg": "7e9b901bdd57f3896088065adbce7d779f43564d7fbf1599f4e0ccae967645e9",
}
MAX_DATA_URI = 2_048        # bytes of data: URIs per page or style sheet, in total
MAX_BYTES = 60_000          # a page or picture larger than this needs a look


# --- Record markers: the RECORD_MARKERS array literal of .github/qa/live_site_check.js, parsed as text. Each marker
# is translated to Python with JavaScript's meaning of \d, \w, \s, \b, the dot, ^ and $. A list or a marker that
# cannot be read that way blocks the publish (fail closed); the guard keeps no list of its own. Outside its declaration
# the name may appear once only, also when \u escapes are decoded, in the site check's one for-of loop at the start of
# a line and outside a /* */ comment, so an alias, a concat or any other change made through the name also blocks the
# publish. Limits: the guard reads text, so code that reaches the list without its name (eval, a decoy loop in a string
# or dead code, a prototype override), a second marker list, or a /* written inside a string or // comment is not seen.
class MarkerListError(ValueError):
    pass


_RM_DECL = re.compile(r"(?m)^[ \t]*(?:const|let|var)[ \t]+RECORD_MARKERS[ \t]*=[ \t]*\[")
_RM_CHANGE = re.compile(r"\bRECORD_MARKERS\s*(?:\.\s*(?:push|unshift|splice|pop|shift|fill|copyWithin|sort|reverse)\b"
                        r"|\.\s*length\s*=(?!=)|\[[^\]\n]*\]\s*=(?!=)|=(?!=))")
_RM_USE = re.compile(r"(?m)^[ \t]*for\s*\(\s*const\s+[A-Za-z_$][\w$]*\s+of\s+RECORD_MARKERS\s*\)")
_JS_FLAGS = {"i": re.I, "m": re.M, "s": re.S, "g": 0, "y": 0, "d": 0}  # u and v change what a pattern means: blocked
_JS_WS = "\\t\\n\\x0b\\x0c\\r \\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000\\ufeff"  # JavaScript's \s
_JS_LT = "\\n\\r\\u2028\\u2029"                                     # JavaScript's line terminators
_JS_W = "A-Za-z0-9_"                                                    # JavaScript's \w (no u flag)
_JS_UESC = re.compile(r"\\u(?:\{([0-9A-Fa-f]+)\}|([0-9A-Fa-f]{4}))")    # \uXXXX and \u{X}, valid in a JavaScript name


def _js_unescape(s):
    """s with each \\u escape decoded, so a name spelled with escapes reads as the name."""
    return _JS_UESC.sub(lambda m: chr(min(int(m.group(1) or m.group(2), 16), 0x10FFFF)), s)


def _in_block_comment(src, pos):
    """True when pos is inside a /* */ comment. A closer counts only after its opener, so "/*/" stays open."""
    k = 0
    while True:
        j = src.find("/*", k)
        if j < 0 or j >= pos:
            return False
        e = src.find("*/", j + 2)
        if e < 0 or pos < e + 2:
            return True
        k = e + 2


def _js_skip(src, i):
    """Index of the next character after white space and comments (inside the array literal)."""
    while i < len(src):
        if src[i] in " \t\r\n":
            i += 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = len(src) if j < 0 else j + 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            if j < 0:
                raise MarkerListError("an unclosed comment in the array")
            i = j + 2
        else:
            break
    return i


def _js_marker_list(src):
    """[(pattern text, flags)] of the one RECORD_MARKERS array literal."""
    decl = [m for m in _RM_DECL.finditer(src) if not _in_block_comment(src, m.start())]
    if len(decl) != 1:
        raise MarkerListError("no RECORD_MARKERS array declaration" if not decl else "RECORD_MARKERS is declared more than once")
    d = decl[0]
    if _RM_CHANGE.search(src, d.end()) or _RM_CHANGE.search(src[:d.start()]):
        raise MarkerListError("RECORD_MARKERS is changed outside its declaration")
    i, out = d.end(), []
    while True:
        i = _js_skip(src, i)
        if i >= len(src):
            raise MarkerListError("the array is not closed")
        if src[i] == "]":
            break
        if src[i] != "/":
            raise MarkerListError(f"element {len(out) + 1} is not a regular-expression literal")
        j, in_class = i + 1, False
        while True:
            if j >= len(src) or src[j] in "\r\n\u2028\u2029":
                raise MarkerListError(f"element {len(out) + 1} is not closed")
            c = src[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                break
            j += 1
        body, j = src[i + 1:j], j + 1
        k = j
        while k < len(src) and (src[k].isalnum() or src[k] in "_$"):
            k += 1
        if not body:
            raise MarkerListError(f"element {len(out) + 1} is empty")
        out.append((body, src[j:k]))
        i = _js_skip(src, k)
        if i < len(src) and src[i] == ",":
            i += 1
            continue
        if i < len(src) and src[i] == "]":
            break
        raise MarkerListError(f"element {len(out)} is not followed by a comma or the array's end")
    tail = src[i + 1:].lstrip(" \t")
    if not (tail.startswith((";", "\n", "\r")) or not tail):
        raise MarkerListError("the array is followed by more than the end of its statement")
    if not tail.startswith(";") and tail.lstrip()[:1] in (".", "[", "(", "+", "-", "*", "/", ",", "?", "&", "|"):
        raise MarkerListError("the array is followed by more than the end of its statement")
    if not out:
        raise MarkerListError("RECORD_MARKERS is empty")
    uses = [m.start() for m in re.finditer(r"\bRECORD_MARKERS\b", src) if not d.start() <= m.start() <= i]
    named = re.findall(r"\bRECORD_MARKERS\b", _js_unescape(src[:d.start()]) + "\n" + _js_unescape(src[i + 1:]))
    loop = [m for m in _RM_USE.finditer(src) if not _in_block_comment(src, m.start())]
    if len(uses) != 1 or len(named) != 1 or len(loop) != 1 or not loop[0].start() <= uses[0] < loop[0].end():
        raise MarkerListError("RECORD_MARKERS is used other than in the site check's one for-of loop")
    return out


def _js_to_py(body, flags):
    """A compiled Python pattern that matches what the JavaScript literal /body/flags matches (no u or v flag)."""
    if any(f not in _JS_FLAGS for f in flags) or len(set(flags)) != len(flags):
        raise MarkerListError(f"flags '{flags}' cannot be read the same way")
    out, i, in_class, n = [], 0, False, len(body)
    ident = {"n": "\\n", "r": "\\r", "t": "\\t", "v": "\\x0b", "f": "\\x0c"}
    while i < n:
        c = body[i]
        if c == "\\":
            if i + 1 >= n:
                raise MarkerListError("a pattern ends with a backslash")
            e = body[i + 1]
            i += 2
            if e in ident:
                out.append(ident[e])
            elif e == "d":
                out.append("0-9" if in_class else "[0-9]")
            elif e == "w":
                out.append(_JS_W if in_class else f"[{_JS_W}]")
            elif e == "s":
                out.append(_JS_WS if in_class else f"[{_JS_WS}]")
            elif e in "DWS" and not in_class:
                out.append({"D": "[^0-9]", "W": f"[^{_JS_W}]", "S": f"[^{_JS_WS}]"}[e])
            elif e == "b" and not in_class:
                out.append(f"(?:(?<![{_JS_W}])(?=[{_JS_W}])|(?<=[{_JS_W}])(?![{_JS_W}]))")
            elif e == "B" and not in_class:
                out.append(f"(?:(?<![{_JS_W}])(?![{_JS_W}])|(?<=[{_JS_W}])(?=[{_JS_W}]))")
            elif e == "b":
                out.append("\\x08")
            elif e == "0" and not (i < n and body[i].isdigit()):
                out.append("\\x00")
            elif e == "x" and re.fullmatch(r"[0-9A-Fa-f]{2}", body[i:i + 2]):
                out.append("\\x" + body[i:i + 2])
                i += 2
            elif e == "u" and re.fullmatch(r"[0-9A-Fa-f]{4}", body[i:i + 4]):
                out.append("\\u" + body[i:i + 4])
                i += 4
            elif e.isdigit() and e != "0" and not in_class:
                out.append("\\" + e)  # a back reference; Python refuses one with no such group (blocked)
            elif not e.isalnum() and e not in "\r\n\u2028\u2029":
                out.append(re.escape(e))
            else:
                raise MarkerListError(f"the escape \\{e} cannot be read the same way")
            continue
        if in_class:
            out.append("]" if c == "]" else "\\[" if c == "[" else c)
            in_class = c != "]"
            i += 1
            continue
        if c == "[":
            neg = body.startswith("[^", i)
            if body.startswith("]", i + (2 if neg else 1)):
                raise MarkerListError("an empty class [] or [^] cannot be read the same way")
            in_class = True
            out.append("[^" if neg else "[")
            i += 2 if neg else 1
            continue
        if c == "(" and body.startswith("(?", i) and not body.startswith(("(?:", "(?=", "(?!", "(?<=", "(?<!"), i):
            raise MarkerListError("a group form other than (?: (?= (?! (?<= (?<! cannot be read the same way")
        if c == ".":
            out.append("." if "s" in flags else f"[^{_JS_LT}]")
        elif c == "$":
            out.append(f"(?=[{_JS_LT}]|\\Z)" if "m" in flags else "\\Z")
        elif c == "^":
            out.append(f"(?:\\A|(?<=[{_JS_LT}]))" if "m" in flags else "\\A")
        else:
            out.append(c)
        i += 1
    if in_class:
        raise MarkerListError("a class is not closed")
    fl = 0
    for f in flags:
        fl |= _JS_FLAGS[f]
    try:
        return re.compile("".join(out), fl & ~re.M)  # ^ and $ are translated above
    except re.error as ex:
        raise MarkerListError(f"Python cannot compile the pattern ({ex.msg})") from None


def record_markers(path):
    """([(source, compiled pattern)], None) or (None, why)."""
    try:
        with open(path, "rb") as f:
            src = f.read().decode("utf-8")
    except (OSError, UnicodeDecodeError) as ex:
        return None, f"the file could not be read ({type(ex).__name__})"
    try:
        out = []
        for k, (body, flags) in enumerate(_js_marker_list(src), 1):
            try:
                out.append((body, _js_to_py(body, flags)))
            except MarkerListError as ex:
                raise MarkerListError(f"marker {k}: {ex}") from None
        return out, None
    except MarkerListError as ex:
        return None, f"RECORD_MARKERS could not be parsed ({ex})"


# --- Embedded data: URIs. Counted in the text as written and as a browser reads it (HTML character references and
# CSS escapes decoded; tabs and line breaks dropped, as URL parsing drops them); the largest count is the one that
# counts. Each URI runs from "data:" to the quote or bracket that closes the value it sits in (an unquoted value ends
# at a space or ">").
_DATA_URI = re.compile(r"(?i)(?<![a-z0-9+.-])data:[ ]*(?:[\w.+-]+/[\w.+-]+)?[ ]*(?:;[^,\"'`<>]*)?,")
_DATA_END = {q: re.compile("[^" + re.escape(s) + "]*") for q, s in
             {'"': '"', "'": "'", "`": "`", "(": ")\"'", "": " \f>"}.items()}
_CSS_ESC = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})[ \t\n\r\f]?|(.))", re.S)


def _css_unescape(s):
    def one(m):
        if m.group(1):
            n = int(m.group(1), 16)
            return chr(n) if 0 < n <= 0x10FFFF and not 0xD800 <= n <= 0xDFFF else "\ufffd"
        return "" if m.group(2) in "\n\r\f" else m.group(2)
    return _CSS_ESC.sub(one, s)


def data_uri_bytes(text):
    unescaped = html.unescape(text)
    best = 0
    for view in (text, unescaped, _css_unescape(text), _css_unescape(unescaped)):
        view = re.sub(r"[\t\n\r]", "", view)
        total, pos = 0, 0
        while True:
            m = _DATA_URI.search(view, pos)
            if not m:
                break
            b = m.start() - 1
            while b >= 0 and view[b] == " ":
                b -= 1
            q = view[b] if b >= 0 and view[b] in "\"'`(" else ""
            end = _DATA_END[q].match(view, m.end()).end()
            total += len(view[m.start():end].encode("utf-8", "replace"))
            pos = max(end, m.end())
        best = max(best, total)
    return best


problems = []
for rel in sorted(ALLOWED):
    if not rel.endswith((".html", ".css")) and rel not in PINNED:
        problems.append(f"{rel}: an allowlisted picture with no pinned SHA-256 in this guard.")
MARKERS, why = record_markers(MARKER_FILE)
if MARKERS is None:
    MARKERS = []
    problems.append(f".github/qa/live_site_check.js: {why}. Without the record-marker list nothing is published.")

for d, dirs, files in os.walk(ROOT):
    for name in sorted(dirs + files):
        p = os.path.join(d, name)
        if os.path.islink(p):
            problems.append(f"{os.path.relpath(p, ROOT).replace(os.sep, '/')}: a symbolic link; the public folder holds plain files only.")
    for f in files:
        p = os.path.join(d, f)
        rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
        if os.path.islink(p):
            continue
        size = os.path.getsize(p)
        if rel not in ALLOWED:
            problems.append(f"{rel}: not on the public allowlist ({size:,} bytes). Data, records and app screenshots stay behind sign-in.")
            continue
        if rel in PINNED:
            with open(p, "rb") as fh:
                if hashlib.sha256(fh.read()).hexdigest() != PINNED[rel]:
                    problems.append(f"{rel}: not the picture the owner agreed to (its SHA-256 differs from the pinned one).")
        if size > MAX_BYTES and not rel.endswith(".html"):
            problems.append(f"{rel}: {size:,} bytes, larger than a logo or style file should be.")
        if rel.endswith((".html", ".css", ".svg")):
            text = open(p, encoding="utf-8", errors="replace").read()
            uris = data_uri_bytes(text)
            if uris > MAX_DATA_URI:
                problems.append(f"{rel}: {uris:,} bytes of embedded data: URIs, more than the {MAX_DATA_URI:,} a page may hold "
                                "(an embedded picture or screenshot).")
            body = re.sub(r"data:[^\"')]{200,}", "", text)  # embedded images are checked by size above, not as text
            if len(body) > MAX_BYTES:
                problems.append(f"{rel}: {len(body):,} characters of text, more than a landing or legal page holds.")
            views = (text, body, html.unescape(text))
            for src, rx in MARKERS:
                if any(rx.search(v) for v in views):
                    problems.append(f"{rel}: contains '{src}', which belongs to the members' app.")
            for m in re.finditer(r"<script\b[^>]*>(.*?)</script>", body, re.S | re.I):
                if len(m.group(1)) > 5_000:
                    problems.append(f"{rel}: an inline script of {len(m.group(1)):,} characters (data or app code).")

if problems:
    print("PUBLIC GUARD: BLOCKED. Nothing was published.")
    for x in problems:
        print(" -", x)
    sys.exit(1)
print(f"PUBLIC GUARD: PASS. {sum(len(f) for _, _, f in os.walk(ROOT))} files, all on the allowlist; "
      f"pictures match their pinned hashes; {len(MARKERS)} record markers from the site check.")
