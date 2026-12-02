"""vt.py: the little of a VT100 that NetHack's tty port uses, as an 80x25 text screen."""
import re

class Screen:
    def __init__(self, rows=25, cols=80):
        self.rows, self.cols = rows, cols
        self.g = [[' '] * cols for _ in range(rows)]
        self.r = self.c = 0
        self.buf = ''
        self.saved = (0, 0)

    def text(self):
        return '\n'.join(''.join(l).rstrip() for l in self.g)

    def _clr(self, r, c0, c1):
        for c in range(c0, c1):
            self.g[r][c] = ' '

    def _put(self, ch):
        if self.c >= self.cols:
            self.c = self.cols - 1
        self.g[self.r][self.c] = ch
        self.c += 1

    def _lf(self):
        if self.r < self.rows - 1:
            self.r += 1
        else:
            self.g.pop(0)
            self.g.append([' '] * self.cols)

    CSI = re.compile(r'\x1b\[([?0-9;]*)([A-Za-z@])')

    def feed(self, data):
        s = self.buf + data
        self.buf = ''
        i = 0
        while i < len(s):
            ch = s[i]
            if ch == '\x1b':
                m = self.CSI.match(s, i)
                if m:
                    self._csi(m.group(1), m.group(2))
                    i = m.end()
                    continue
                # an escape sequence cut off at the end of this read: keep it for the next
                if i + 1 >= len(s) or (s[i + 1] in '()' and i + 2 >= len(s)) or \
                        re.fullmatch(r'\x1b\[[?0-9;]*', s[i:]):
                    self.buf = s[i:]
                    return
                nx = s[i + 1]
                if nx in '()':
                    i += 3
                elif nx == '7':
                    self.saved = (self.r, self.c); i += 2
                elif nx == '8':
                    self.r, self.c = self.saved; i += 2
                elif nx == 'M':
                    self.r = max(0, self.r - 1); i += 2
                else:
                    i += 2              # ESC =, ESC >, ESC D ...
                continue
            if ch == '\r':
                self.c = 0
            elif ch == '\n':
                self._lf()
            elif ch == '\b':
                self.c = max(0, self.c - 1)
            elif ch in '\x07\x0e\x0f\x00':
                pass
            elif ch == '\t':
                self.c = min(self.cols - 1, (self.c // 8 + 1) * 8)
            else:
                self._put(ch)
            i += 1

    def _csi(self, p, f):
        args = [int(x) if x.isdigit() else 0 for x in p.lstrip('?').split(';')] if p else []
        a0 = args[0] if args else 0
        if f in 'Hf':
            r = (args[0] if len(args) > 0 and args[0] else 1) - 1
            c = (args[1] if len(args) > 1 and args[1] else 1) - 1
            self.r, self.c = min(r, self.rows - 1), min(c, self.cols - 1)
        elif f == 'A':
            self.r = max(0, self.r - (a0 or 1))
        elif f == 'B':
            self.r = min(self.rows - 1, self.r + (a0 or 1))
        elif f == 'C':
            self.c = min(self.cols - 1, self.c + (a0 or 1))
        elif f == 'D':
            self.c = max(0, self.c - (a0 or 1))
        elif f == 'J':
            if a0 == 0:
                self._clr(self.r, self.c, self.cols)
                for r in range(self.r + 1, self.rows):
                    self._clr(r, 0, self.cols)
            elif a0 == 2:
                for r in range(self.rows):
                    self._clr(r, 0, self.cols)
        elif f == 'K':
            if a0 == 0:
                self._clr(self.r, self.c, self.cols)
            elif a0 == 1:
                self._clr(self.r, 0, self.c + 1)
            else:
                self._clr(self.r, 0, self.cols)
        # m (attributes), h/l (modes), r (scroll region): no effect on the text
