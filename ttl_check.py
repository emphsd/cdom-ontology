"""Rough Turtle check (no RDF library available): tokenizes, checks strings, IRIs,
brackets, prefixes used vs declared, statement terminators, and that every term used
from cdom: is defined somewhere in the given vocabulary files."""
import re, sys
from pathlib import Path

TOKEN = re.compile(r'''
  (?P<comment>\#[^\n]*)
 |(?P<long>"""(?:[^"\\]|\\.|"(?!""))*""")
 |(?P<str>"(?:[^"\\\n]|\\.)*")
 |(?P<iri><[^<>"{}|^`\\\s]*>)
 |(?P<dir>@prefix|@base)
 |(?P<lang>@[a-zA-Z]+(?:-[a-zA-Z0-9]+)*)
 |(?P<dt>\^\^)
 |(?P<pname>(?:[A-Za-z][\w\-.]*)?:(?:[\w\-]+(?:[\w\-.]*[\w\-])?)?)
 |(?P<num>[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
 |(?P<kw>\ba\b|true|false)
 |(?P<punct>[.;,\[\]()])
 |(?P<ws>\s+)
 |(?P<bad>.)
''', re.X | re.S)

def check(path: Path, known: set[str] | None):
    text = path.read_text()
    errors, declared, used, cdom_terms = [], set(), set(), set()
    stack, line = [], 1
    toks = []
    for m in TOKEN.finditer(text):
        kind, val = m.lastgroup, m.group()
        if kind == "bad":
            errors.append(f"line {line}: unexpected {val!r}")
        if kind not in ("ws", "comment"):
            toks.append((kind, val, line))
        line += val.count("\n")
    i = 0
    while i < len(toks):
        kind, val, ln = toks[i]
        if kind == "dir" and val == "@prefix":
            p = toks[i+1][1]; declared.add(p.split(":")[0])
            if toks[i+2][0] != "iri" or toks[i+3][1] != ".":
                errors.append(f"line {ln}: bad @prefix")
            i += 4; continue
        if kind == "pname":
            pre, local = val.split(":", 1)
            used.add(pre)
            if pre == "cdom" and local: cdom_terms.add(local)
            if val.endswith("."): errors.append(f"line {ln}: name ends with '.': {val}")
        if val in "[(": stack.append((val, ln))
        if val in "])":
            if not stack or {"]": "[", ")": "("}[val] != stack[-1][0]:
                errors.append(f"line {ln}: unbalanced {val}")
            else: stack.pop()
        i += 1
    if stack: errors.append(f"unclosed {stack[-1][0]} from line {stack[-1][1]}")
    for p in sorted(used - declared): errors.append(f"prefix not declared: {p}:")
    # last significant token must be '.'
    if toks and toks[-1][1] != ".": errors.append("file does not end with '.'")
    # '.' must not appear inside brackets
    depth = 0
    for kind, val, ln in toks:
        if val in "[(": depth += 1
        elif val in "])": depth -= 1
        elif val == "." and depth > 0: errors.append(f"line {ln}: '.' inside brackets")
        elif val == "," and False: pass
    # two terms in a row without separator inside a predicate-object list is hard to check; skip
    if known is not None:
        for t in sorted(cdom_terms - known):
            errors.append(f"cdom:{t} is used but not defined in the vocabulary")
    return errors, cdom_terms

def defined_terms(files):
    terms = set()
    for f in files:
        for m in re.finditer(r'^cdom:([\w\-]+)\s', Path(f).read_text(), re.M):
            terms.add(m.group(1))
    return terms

if __name__ == "__main__":
    vocab = [a for a in sys.argv[1:] if a.endswith("cdom.ttl") or a.endswith("cdom_forms.ttl")]
    known = defined_terms(vocab)
    ok = True
    for f in sys.argv[1:]:
        errs, _ = check(Path(f), known)
        print(f"{f}: {'OK' if not errs else str(len(errs)) + ' problem(s)'}")
        for e in errs[:30]: print("   ", e)
        ok &= not errs
    sys.exit(0 if ok else 1)
