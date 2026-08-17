"""json_errors.parser — a JSON parser with precise error positions and
recovery.

SPDX-License-Identifier: Apache-2.0

Lexer -> token stream (kind, value, line:col), reporting bad tokens
(unterminated strings, invalid escapes, malformed numbers, illegal chars)
and skipping them; Parser -> recursive descent with panic-mode recovery
(skip to the next `,` `}` `]`, or insert the missing `,`/`:`) so ONE pass
reports MANY errors; Report -> compiler-style diagnostics: the source line
and a caret ^ at the exact column of the problem.

API: parse(text) -> (tree, errors) never raises; loads(text) raises
JSONError carrying the rendered diagnostics (a ValueError, like
json.JSONDecodeError, so existing except ValueError code still works).
"""

import re
from bisect import bisect_right
from collections import namedtuple

PUNCT = {
    "{": "LBRACE",
    "}": "RBRACE",
    "[": "LBRACKET",
    "]": "RBRACKET",
    ":": "COLON",
    ",": "COMMA",
}
_LIT = {"true": "TRUE", "false": "FALSE", "null": "NULL"}
_ESC = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
_HEX = "0123456789abcdefABCDEF"
_NUM = r"-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?"
_VALS = {"STRING", "NUMBER", "TRUE", "FALSE", "NULL", "LBRACE", "LBRACKET"}
_ERR = object()  # sentinel: an entry/value that failed to parse

Token = namedtuple("Token", "kind value line col raw")


def desc(tok):  # human-readable token, for error messages
    if tok.kind == "STRING":
        return f"string {tok.value!r}"
    if tok.kind == "NUMBER":
        return f"number {tok.raw}"
    if tok.kind == "IDENT":
        return f"identifier {tok.raw!r}"
    return "end of input" if tok.kind == "EOF" else repr(tok.raw)


# --- Lexer: text -> token stream (errors reported, then skipped) ----------


def lex(text):
    """Tokenize `text`; return (tokens, errors)."""
    lines = [0] + [j + 1 for j, c in enumerate(text) if c == "\n"]
    errors = []

    def pos(i):  # 1-based (line, col) of byte offset i
        n = bisect_right(lines, i)
        return n, i - lines[n - 1] + 1

    def err(msg, i, span=1):
        line, col = pos(i)
        errors.append((msg, line, col, span))

    def string(i):
        start, out = i, []
        i += 1  # opening quote
        while True:
            if i >= len(text):
                err("unterminated string (missing closing quote)", start)
                break
            c = text[i]
            if c == '"':
                i += 1
                break
            if c == "\\":
                esc = i
                i += 1
                if i >= len(text):
                    err("unterminated string (missing closing quote)", start)
                    break
                e = text[i]
                i += 1
                if e == "u":
                    h = text[i : i + 4]
                    if len(h) < 4 or any(x not in _HEX for x in h):
                        err(
                            f"invalid \\u escape (need 4 hex digits, got {h!r})", esc, 2
                        )
                        i += len(h)
                    else:
                        out.append(chr(int(h, 16)))
                        i += 4
                elif e in '"\\/bfnrt':
                    out.append(_ESC.get(e, e))
                else:
                    err(f"invalid escape sequence '\\{e}'", esc, 2)
            elif ord(c) < 0x20:
                err("unescaped control character in string", i)
                i += 1
            else:
                out.append(c)
                i += 1
        line, col = pos(start)
        return Token("STRING", "".join(out), line, col, text[start:i]), i

    def number(i):
        start = i
        while i < len(text) and text[i] in "0123456789.eE+-":
            i += 1
        raw = text[start:i]
        if (raw[0] == "0" and len(raw) > 1 and raw[1] != ".") or not re.fullmatch(
            _NUM, raw
        ):
            err(f"invalid number literal {raw!r}", start, len(raw))
            value = None
        else:
            value = float(raw) if any(c in raw for c in ".eE") else int(raw)
        line, col = pos(start)
        return Token("NUMBER", value, line, col, raw), i

    def ident(i):
        start = i
        while i < len(text) and (text[i].isalnum() or text[i] == "_"):
            i += 1
        raw = text[start:i]
        line, col = pos(start)
        return Token(_LIT.get(raw, "IDENT"), raw, line, col, raw), i

    toks = []
    i = 0
    while i < len(text):
        c = text[i]
        if c in " \t\r\n":
            i += 1
        elif c in PUNCT:
            line, col = pos(i)
            toks.append(Token(PUNCT[c], None, line, col, c))
            i += 1
        elif c == '"':
            tok, i = string(i)
            toks.append(tok)
        elif c.isdigit() or c == "-":
            tok, i = number(i)
            toks.append(tok)
        elif c.isalpha() or c == "_":
            tok, i = ident(i)
            toks.append(tok)
        else:
            err(f"unexpected character {c!r}", i)
            i += 1
    line, col = pos(len(text))
    toks.append(Token("EOF", None, line, col, ""))
    return toks, errors


# --- Parser: token stream -> tree, with panic-mode recovery ---------------


def parse_tokens(tokens):
    """Recursive descent over `tokens`; return (tree, errors)."""
    errors = []
    at = 0

    def peek():
        return tokens[at]

    def advance():
        nonlocal at
        tok = tokens[at]
        at += 1
        return tok

    def err(msg, tok):
        errors.append((msg, tok.line, tok.col, max(1, len(tok.raw))))

    def sync(kinds):  # skip tokens until one of `kinds` (or EOF)
        nonlocal at
        while tokens[at].kind not in kinds and tokens[at].kind != "EOF":
            at += 1

    def container(close, is_obj):
        nonlocal at
        other = "RBRACKET" if is_obj else "RBRACE"
        cl = "}" if is_obj else "]"
        acc = {} if is_obj else []
        at += 1  # '{' or '['
        comma = False
        while True:
            t = tokens[at]
            if t.kind == close:
                if comma and acc:
                    err(f"trailing comma before {cl!r}", t)
                at += 1
                return acc
            if t.kind == "EOF":
                err(
                    f"unterminated {'object' if is_obj else 'array'} (missing {cl!r})",
                    t,
                )
                return acc
            if t.kind == other:
                err(
                    f"expected {cl!r} to close "
                    f"{'object' if is_obj else 'array'}, found {t.raw!r}",
                    t,
                )
                at += 1
                continue
            key = None
            if is_obj:
                if t.kind == "STRING":
                    key = t.value
                    at += 1
                    comma = False
                elif t.kind == "COMMA":
                    err("unexpected ',' (expected a string key)", t)
                    at += 1
                    comma = True
                    continue
                else:
                    err(f"expected a string key, found {desc(t)}", t)
                    sync({"COLON", "COMMA", close, other})
                    comma = False
                    if tokens[at].kind != "COLON":
                        continue  # entry abandoned
                if tokens[at].kind != "COLON":
                    err(f"expected ':' after key, found {desc(tokens[at])}", tokens[at])
                    sync({"COMMA", close, other})
                    comma = tokens[at].kind == "COMMA"
                    continue
                at += 1
            val = value()
            if val is not _ERR:
                if isinstance(acc, dict):
                    if key is not None:
                        acc[key] = val
                else:
                    acc.append(val)
            comma = False
            t = tokens[at]
            if t.kind == "COMMA":
                at += 1
                comma = True
            elif t.kind == "STRING" and is_obj:
                err(f"expected ',' between object entries, found {desc(t)}", t)
            elif t.kind in _VALS and not is_obj:
                err(f"expected ',' between array elements, found {desc(t)}", t)
            elif t.kind not in (close, "EOF"):
                err(f"expected ',' or {cl!r}, found {desc(t)}", t)
                at += 1

    def value():
        nonlocal at
        t = tokens[at]
        if t.kind == "LBRACE":
            return container("RBRACE", True)
        if t.kind == "LBRACKET":
            return container("RBRACKET", False)
        if t.kind in ("TRUE", "FALSE", "NULL"):
            at += 1
            return {"TRUE": True, "FALSE": False, "NULL": None}[t.kind]
        if t.kind in ("STRING", "NUMBER"):
            at += 1
            return t.value
        err(f"expected a JSON value, found {desc(t)}", t)
        sync({"COMMA", "RBRACE", "RBRACKET"})
        return _ERR

    t = tokens[0]
    if t.kind == "EOF":
        err("empty input: expected a JSON value", t)
        return None, errors
    val = value()
    if tokens[at].kind != "EOF":
        err(f"unexpected {desc(tokens[at])} after end of document", tokens[at])
        sync({"EOF"})
    return val, errors


# --- diagnostics + driver -------------------------------------------------


def render_errors(errors, text):
    lines = text.split("\n")
    w = max(len(str(e[1])) for e in errors)
    out = []
    for msg, line, col, span in errors:
        ln = lines[line - 1] if line <= len(lines) else ""
        span = min(span, max(1, len(ln) - col + 1))
        out += [
            f"error: {msg}",
            f"{line:>{w}} | {ln}",
            f"{'':>{w}} | {' ' * (col - 1)}{'^' * span}",
        ]
    return "\n".join(out)


def parse(text):
    """Lex + parse `text`; return (tree, errors) in source order."""
    toks, lerrs = lex(text)
    tree, perrs = parse_tokens(toks)
    return tree, sorted(lerrs + perrs, key=lambda e: (e[1], e[2]))


def dump_tokens(text):
    toks, _ = lex(text)
    w = max(len(t.raw) for t in toks)
    for t in toks:
        print(f"{t.kind:<8} {t.raw:>{w}}  {t.line}:{t.col}")


class JSONError(ValueError):
    """Raised by loads() when the text is not valid JSON.

    Carries the rendered diagnostics: `str(e)` is the compiler-style
    report (source line + caret per error); `e.errors` is the raw list
    of (message, line, col, span) tuples.
    """

    def __init__(self, text, errors):
        self.text = text
        self.errors = errors
        super().__init__(render_errors(errors, text))


def loads(text):
    """Parse `text`; raise JSONError with full diagnostics on any error,
    else return the tree (a drop-in for json.loads on the happy path)."""
    tree, errors = parse(text)
    if errors:
        raise JSONError(text, errors)
    return tree
