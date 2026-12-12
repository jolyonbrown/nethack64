#!/usr/bin/env python3
"""symbols.py RC OUT.json: for replay.py --symbols, the glyphs an options file's symbol
options (dungeon, traps, monsters, objects: set only in a file, which the C128 has none of)
show on the host, each with the C128's defaults it may stand for.

A remapped glyph maps to every default of the symbols it replaces, so {']': '+'} for
BotHack's closed doors, {'X': ' '} for its ghosts (and X stays X, a xorn). The defaults are
read from port/src/drawing.c and the headers it uses.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'port')


def cchar(lit, defs):
    """a C character literal or a DEF_/_SYM macro, as a character"""
    lit = lit.strip()
    if lit.startswith("'"):
        return {'\\\\': '\\', "\\'": "'", '\\0': '\0'}.get(lit[1:-1], lit[1:-1])
    return defs.get(lit, '\0')


def defaults():
    """(defsyms, def_monsyms, def_oc_syms) of port/src/drawing.c"""
    defs = {}
    for h in ('monsym.h', 'objclass.h'):
        for m in re.finditer(r"#define\s+(\w+)\s+('(?:\\.|[^'])')", open(os.path.join(SRC, 'include', h)).read()):
            defs[m.group(1)] = cchar(m.group(2), defs)
    src = open(os.path.join(SRC, 'src', 'drawing.c')).read()
    src = re.sub(r'#else.*?#endif', '', src, flags=re.S)      # SINKS: the sink's other spelling

    def array(name):
        body = re.search(name + r'\[\w+\] = \{(.*?)\n\};', src, re.S).group(1)
        body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
        return body
    dsyms = [cchar(m.group(1), defs)
             for m in re.finditer(r"\{('(?:\\.|[^'])+')\s*,", array('defsyms'))]
    msyms = [cchar(x, defs) for x in array('def_monsyms').split(',') if x.strip()]
    osyms = [cchar(x, defs) for x in array('def_oc_syms').split(',') if x.strip()]
    return dsyms, msyms, osyms


def unescape(s):
    """the options file's backslash escapes (options.c escapes(), the plain ones)"""
    return re.sub(r'\\(.)', r'\1', s)


def main():
    dsyms, msyms, osyms = defaults()
    assert len(dsyms) == 92, len(dsyms)
    table = {}

    def remap(new, olds):
        for n, o in zip(new, olds):
            if n != o and o != '\0':
                table.setdefault(n, '')
                if o not in table[n]:
                    table[n] += o
    for line in open(sys.argv[1]):
        m = re.match(r'OPTIONS=(dungeon|traps|monsters|objects):(.*)$', line.rstrip('\n'))
        if not m:
            continue
        val = unescape(m.group(2))
        if m.group(1) == 'dungeon':
            remap(val, dsyms[:41])
        elif m.group(1) == 'traps':
            remap(val, dsyms[41:63])
        elif m.group(1) == 'monsters':
            remap(val, msyms[1:])         # [0] holds the place of "no class"
        else:
            remap(val, osyms[1:])
    json.dump(table, open(sys.argv[2], 'w'), indent=0, sort_keys=True)
    print(' '.join('%r->%r' % kv for kv in sorted(table.items())))


if __name__ == '__main__':
    main()
