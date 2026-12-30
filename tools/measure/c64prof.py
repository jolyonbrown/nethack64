#!/usr/bin/env python3
"""c64prof.py - where the C64 build's time goes: a recorded game replayed in x64sc with the
program counter sampled all the while, the samples put to functions through the build's
map (docs/C64-PROFILE.md).

usage: tools/measure/c64prof.py run LOG.json BUILD OUT.json [--stop N]
       tools/measure/c64prof.py faults LOG.json BUILD OUT.json [--stop N]
       tools/measure/c64prof.py refs LOG.json BUILD OUT.log [--stop N]
       tools/measure/c64prof.py banks LOG.json BUILD OUT.json [--stop N]
       tools/measure/c64prof.py report OUT.json [--top 40] [--json REPORT.json]

run boots BUILD as tools/parity/replay.py does and types LOG's keys one logged command at a
time. While the game works on a command, the tool asks VICE for the registers again and
again. Each request stops the emulator; VICE services it at the next frame's start (raster
line 0 or 311), so a sample is the machine's state at a frame boundary, a fixed point of
emulated time that the game does not see. Each sample records PC with the bank shadows
(nh_bank, nh_window) and $01. A command ends when the game stops in sys_waitkey with the
keyboard buffer empty (the same checkpoint as replay.py's). After each command the
generator's state is compared with the log's: a difference stops the run.

The bias: in warp mode, a frame that costs VICE more host time is a little likelier to be
the one sampled. REU DMA is cheap to emulate per cycle, so the bank loads (nh_map's
`sta $df01`) may be under-sampled; nh_fetches, read at the start and end, gives their exact
count to set against the samples.

faults replays the same way but samples nothing: a checkpoint on nh_far_fault's entry records
every fault of the far cache, its space (A) and page (X), with the frame the clock will take
(nh_clock, farlast, farpins) and what that frame holds, so the write-backs can be put to
spaces too.

refs replays with a tracepoint, which logs without stopping, at each place where the far
translation routines know the page (farxoN's cpx, which has the low byte in A too;
nh_farxzN's cmp, after its sta of the low byte, a tracepoint of its own; nh_far_page's entry):
VICE's monitor log, OUT.log, then holds every far reference with the cycle count, the
stream tools/measure/farsim.py replays through other caches. A "command N" line from the
tool's own trace comment would need the text monitor, so commands are not marked.

calls --func NAME counts the callers of a resident function: a checkpoint on its entry
records the return address on the stack with the banks mapped (a caller reached through
nh_bankcall shows as nh_bankcall).

banks records every 16 KB code bank load from the REU: a checkpoint on nh_map's store of the
new window bank, with the bank it replaces, whether a call or a return asked for it (the
return address nh_map was called with), and for a call its target function (from the
trampoline's bank-call data, which nh_bankcall's patched operand points at).

report puts each sample to a function: code at $8000-$BFFF by the bank the shadows name, the
rest by its resident address; the KERNAL's ROM and anything unmapped are named as such.
"""
import argparse
import bisect
import collections
import json
import os
import re
import select
import struct
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "parity"))
import vice as vm  # noqa: E402
import common  # noqa: E402

STOPPED = 0x62


def near(mapfile, name):
    m = re.search(r"^--:([0-9a-f]{4}) - ([0-9a-f]{4}) : %s," % re.escape(name), mapfile, re.M)
    return int(m.group(1), 16) if m else None


class Sampler:
    def __init__(self, port, build):
        self.v = vm.Vice(port)
        m = open(os.path.join(build, "nethack.map")).read()
        self.shadow = near(m, "nh_bank")
        assert near(m, "nh_cartoff") == self.shadow + 1 and near(m, "nh_window") == self.shadow + 2
        self.fetches_at = near(m, "nh_fetches")
        self.counters = {k: near(m, k) for k in ("nh_faults", "nh_writebacks")}
        self.fault_at = near(m, "nh_far_fault")
        self.cache = {k: near(m, k) for k in ("nh_frame_space", "nh_frame_page", "nh_clock",
                                              "farlast", "farpins")}
        _, avail = self.v.cmd(vm.CMD_REGISTERS_AVAILABLE, b"\x00")
        (count,) = struct.unpack("<H", avail[:2])
        p, self.pc_id = 2, None
        for _ in range(count):
            size, rid, nlen = avail[p], avail[p + 1], avail[p + 3]
            if avail[p + 4:p + 4 + nlen].decode() == "PC":
                self.pc_id = rid
            p += size + 1
        self.samples = collections.Counter()
        self.n = 0

    def pc(self):
        """the registers (stopping the emulator), and PC from them"""
        _, rb = self.v.cmd(vm.CMD_REGISTERS_GET, b"\x00")
        (count,) = struct.unpack("<H", rb[:2])
        p = 2
        for _ in range(count):
            size, rid = rb[p], rb[p + 1]
            if rid == self.pc_id:
                return struct.unpack("<H", rb[p + 2:p + 4])[0]
            p += size + 1
        raise RuntimeError("no PC in the registers")

    def sample(self):
        pc = self.pc()
        bank, cartoff, window = self.v.mem_get(self.shadow, 3)
        port01 = self.v.mem_get(0x01, 1)[0]
        self.samples[(pc, bank, window, port01)] += 1
        self.n += 1
        return pc

    def regs(self):
        """A and X, by name"""
        if not hasattr(self, "names"):
            _, avail = self.v.cmd(vm.CMD_REGISTERS_AVAILABLE, b"\x00")
            (count,) = struct.unpack("<H", avail[:2])
            p, self.names = 2, {}
            for _ in range(count):
                size, rid, nlen = avail[p], avail[p + 1], avail[p + 3]
                self.names[rid] = avail[p + 4:p + 4 + nlen].decode()
                p += size + 1
        _, rb = self.v.cmd(vm.CMD_REGISTERS_GET, b"\x00")
        (count,) = struct.unpack("<H", rb[:2])
        p, out = 2, {}
        for _ in range(count):
            size, rid = rb[p], rb[p + 1]
            out[self.names.get(rid)] = struct.unpack("<H", rb[p + 2:p + 4])[0]
            p += size + 1
        return out

    def victim(self):
        """the frame nh_far_fault's clock will take, as its code does, and what it holds"""
        c = self.cache
        spaces = self.v.mem_get(c["nh_frame_space"], 8)
        pages = self.v.mem_get(c["nh_frame_page"], 8)
        clock = self.v.mem_get(c["nh_clock"], 1)[0]
        last = self.v.mem_get(c["farlast"], 1)[0]
        pins = set(self.v.mem_get(c["farpins"], 4))
        frames = self.frames_page
        x = clock
        while True:
            x = x + 1 if x + 1 < 8 else 0
            if frames + x != last and frames + x not in pins:
                return spaces[x], pages[x]

    def fetches(self):
        b = self.v.mem_get(self.fetches_at, 2)
        return b[0] | b[1] << 8

    def counts(self):
        """the far runtime's faults and write-backs (16-bit counters), where the build has them"""
        out = {}
        for k, at in self.counters.items():
            if at is not None:
                b = self.v.mem_get(at, 2)
                out[k] = b[0] | b[1] << 8
        return out

    def events_pending(self):
        r, _, _ = select.select([self.v.sock], [], [], 0)
        return bool(r)

    def keys(self, data, lo, hi, limit=1800, on_fault=None):
        """type data, sampling until the game waits for a key again with the buffer empty;
        with on_fault, sample nothing and call it at each stop on nh_far_fault's entry"""
        v = self.v
        _, cp = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack("<HHBBBB", lo, lo, 1, 1, 4, 0))
        fcp = None
        if on_fault and self.fault_at is not None:
            _, fcp = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack("<HHBBBB", self.fault_at,
                                                                  self.fault_at, 1, 1, 4, 0))
        deadline = time.monotonic() + limit
        try:
            for i in range(0, len(data), 10):
                chunk = data[i:i + 10]
                v.mem_set(0x0277, chunk)
                v.mem_set(0xc6, [len(chunk)])
                v.resume()
                while True:
                    if time.monotonic() > deadline:
                        return False
                    hit = None
                    if on_fault and not self.events_pending():
                        v.sock.settimeout(max(1.0, deadline - time.monotonic()))
                        try:
                            typ, _, rid, body = v._read_response()
                        except OSError:
                            return False
                        if rid == vm.EVENT_ID and typ == STOPPED:
                            hit = int.from_bytes(body[:2], "little")
                    while self.events_pending():
                        typ, _, rid, body = v._read_response()
                        if rid == vm.EVENT_ID and typ == STOPPED:
                            hit = int.from_bytes(body[:2], "little")
                    if hit is not None:
                        # stopped at the checkpoint: not a sample (it is not a frame boundary)
                        if on_fault and hit == self.fault_at:
                            on_fault()
                            v.resume()
                            continue
                        if lo <= hit < hi and v.mem_get(0xc6, 1)[0] == 0:
                            break
                        v.resume()
                        continue
                    if on_fault:
                        continue
                    pc = self.sample()
                    if lo <= pc < hi and v.mem_get(0xc6, 1)[0] == 0:
                        break
                    v.resume()
            return True
        finally:
            v.sock.settimeout(10)
            v.cmd(0x13, cp[:4])
            if fcp:
                v.cmd(0x13, fcp[:4])


def run(a):
    d = json.load(open(a.log))
    log = d["log"][:a.stop] if a.stop else d["log"]
    if not common.is_c64(a.build):
        sys.exit("c64prof.py profiles the C64 build (nethack.crt)")
    sym = common.symbols(a.build)
    lo, hi = sym["waitkey"]
    port = int(os.environ.get("VICE_PORT", vm.DEFAULT_PORT))
    reu = os.path.join(common.WORK, "c64prof-%d.reu" % port)
    extra = ["-monlog", "-monlogname", os.path.abspath(a.out)] if a.cmd == "refs" else []
    if extra and os.path.exists(a.out):
        os.remove(a.out)
    common.boot_c64(a.build, reu, extra=extra)
    s = Sampler(port, a.build)
    m = open(os.path.join(a.build, "nethack.map")).read()
    s.frames_page = near(m, "nh_frames") >> 8
    faults = collections.Counter()
    evicted = collections.Counter()
    callers = collections.Counter()
    page_callers = collections.Counter()
    seq = []

    routines = translation_routines(m)
    bank_at = s.shadow

    def on_fault():
        r = s.regs()
        sp, pg = r["A"], r["X"]
        vs, vp = s.victim()
        faults[(sp, pg)] += 1
        evicted[vs] += 1
        # the caller: nh_far_fault is reached by jsr from farxoN (nothing else on the stack
        # above the caller's return), by jsr from nh_farxzN after a pha of the low byte, or
        # by jmp from nh_far_page (the caller's return on top)
        stack = s.v.mem_get(0x100 + ((r["SP"] + 1) & 0xff), 5)
        ret0 = (stack[0] | stack[1] << 8) + 1
        kind = routine_kind(routines, ret0)
        if kind == "xo":
            caller = (stack[2] | stack[3] << 8) + 1
        elif kind == "xz":
            caller = (stack[3] | stack[4] << 8) + 1
        else:
            caller = ret0
        if caller is not None:
            bank, _, window = s.v.mem_get(bank_at, 3)
            callers[(caller, bank, window)] += 1
            page_callers[(sp, pg, caller, bank, window)] += 1
        if len(seq) < 2000000:
            seq.append((sp, pg))
    hook = on_fault if a.cmd == "faults" else None
    loads = collections.Counter()
    if a.cmd == "banks":
        bk = bank_points(m, os.path.join(a.build, "nethack.prg"))
        s.fault_at = bk["store"]
        code = code_ranges(m)

        def on_load():
            r = s.regs()
            new = r["A"]
            old = s.v.mem_get(bk["window"], 1)[0]
            top = s.v.mem_get(0x100 + ((r["SP"] + 1) & 0xff), 2)
            ret = top[0] | top[1] << 8
            if ret == bk["call_ret"]:
                op = s.v.mem_get(bk["l1"], 2)
                ptr = op[0] | op[1] << 8
                data = s.v.mem_get(ptr + 1, 3)
                target = data[1] | data[2] << 8
                name = lookup(code.get(data[0]), target) or "$%04x" % target
                kind = "call"
            elif ret == bk["return_ret"]:
                name, kind = "", "return"
            else:
                name, kind = "$%04x" % ret, "other"
            loads[(kind, old, new, name)] += 1
        hook = on_load
    if a.cmd == "calls":
        s.fault_at = near(m, a.func)

        def on_call():
            r = s.regs()
            top = s.v.mem_get(0x100 + ((r["SP"] + 1) & 0xff), 2)
            bank, _, window = s.v.mem_get(bank_at, 3)
            callers[((top[0] | top[1] << 8) + 1, bank, window)] += 1
        hook = on_call
    if a.cmd == "refs":
        s.fault_at = None
        hook = lambda: None  # noqa: E731 - sample nothing, only wait for the key waits

    def state():
        return "".join("%02x" % b for b in reversed(s.v.mem_get(sym["rng"], 6)))

    def jiffies():
        b = s.v.mem_get(0xa0, 3)
        return b[0] << 16 | b[1] << 8 | b[2]

    if d.get("wizard"):
        s.v.mem_set(sym["flags"] + 7, [1])
    name = ("wizard" if d.get("wizard") else "Agent") + "\n"
    if not s.keys(vm.ascii_to_petscii(name), lo, hi):
        sys.exit("the C64 did not reach character selection")
    if a.cmd == "refs":
        for addr in trace_points(m):
            s.v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack("<HHBBBB", addr, addr, 0, 1, 4, 0))
    s.samples.clear()
    s.n = 0
    faults.clear()
    evicted.clear()
    callers.clear()
    page_callers.clear()
    loads.clear()
    del seq[:]
    f0, j0, t0, c0 = s.fetches(), jiffies(), time.time(), s.counts()
    c_prev, c_tot = dict(c0), collections.Counter()
    out_path = a.out + ".json" if a.cmd == "refs" else a.out

    def save(done, final):
        """write what there is so far (each 50 commands too: a long game must not be lost)"""
        fetches = (s.fetches() - f0) % 65536
        jif = (jiffies() - j0) % 0x4F1A01
        out = {"log": a.log, "build": a.build, "commands": done, "samples": s.n,
               "jiffies": jif, "fetches": fetches, "far": dict(c_tot), "complete": final,
               "counts": [[pc, b, w, p, n] for (pc, b, w, p), n in sorted(s.samples.items())]}
        if a.cmd == "faults":
            out.update({"faults": [[sp, pg, n] for (sp, pg), n in sorted(faults.items())],
                        "evicted": {str(k): n for k, n in sorted(evicted.items())},
                        "callers": [[pc, b, w, n] for (pc, b, w), n in sorted(callers.items())],
                        "page_callers": [[sp, pg, pc, b, w, n] for (sp, pg, pc, b, w), n
                                         in sorted(page_callers.items())],
                        "sequence": seq})
        if a.cmd == "calls":
            out.update({"func": a.func, "faults": [], "evicted": {},
                        "callers": [[pc, b, w, n] for (pc, b, w), n in sorted(callers.items())]})
        if a.cmd == "banks":
            out["loads"] = [[k, o, nw, nm, n] for (k, o, nw, nm), n in sorted(loads.items())]
        json.dump(out, open(out_path + ".tmp", "w"))
        os.replace(out_path + ".tmp", out_path)
        if final:
            print("%d commands, %d samples over %.0f s of the C64's time (one a %.0f ms); %d "
                  "REU bank loads; far runtime %s" % (done, s.n, jif / 60.0,
                                                     1000.0 * jif / 60.0 / max(s.n, 1),
                                                     fetches, dict(c_tot)))

    done = 0
    for i, e in enumerate(log):
        if e.get("eof") or e.get("stuck"):
            break
        if not s.keys(vm.ascii_to_petscii(e.get("c128_keys", e["keys"])), lo, hi, on_fault=hook):
            sys.exit("command %d: the C64 did not come back to a key wait" % i)
        if e.get("rng") and state() != e["rng"][1]:
            sys.exit("command %d: generator state %s, the log has %s" % (i, state(), e["rng"][1]))
        done += 1
        c_now = s.counts()      # read every command: the 16-bit counters wrap
        for k in c_now:
            c_tot[k] += (c_now[k] - c_prev[k]) % 65536
        c_prev = c_now
        if i % 50 == 0:
            print("%5d  %6.0f s  %d samples" % (i, time.time() - t0, s.n), flush=True)
            save(done, final=False)
    save(done, final=True)
    s.v.resume()


def bank_points(mapfile, prg):
    """where nh_map stores a new REU window bank, nh_bankcall's patched data pointer (l1's
    operand), and the return addresses nh_map sees from a call and from a return (bret)"""
    image = open(prg, "rb").read()
    load = image[0] | image[1] << 8

    def code(a, n):
        return image[2 + a - load:2 + a - load + n]
    nm, window, bc = near(mapfile, "nh_map"), near(mapfile, "nh_window"), near(mapfile, "nh_bankcall")
    body = code(nm, 64)
    st = bytes([0x8D, window & 0xFF, window >> 8])
    store = nm + body.index(st, 1)          # the first store is nh_bank's, at 0: skip it
    jsr = bytes([0x20, nm & 0xFF, nm >> 8])
    bcb = code(bc, 0x60)
    first = bcb.index(jsr)
    second = bcb.index(jsr, first + 1)
    assert bcb[first - 3] == 0xB9           # l1: lda $ffff, y just before the first jsr
    return {"store": store, "window": window, "l1": bc + first - 2,
            "call_ret": bc + first + 2, "return_ret": bc + second + 2}


def translation_routines(mapfile):
    """[(start, end, "xo" or "xz")] of the far runtime's translation routines"""
    out = []
    for m in re.finditer(r"^--:([0-9a-f]{4}) - ([0-9a-f]{4}) : (farxo\d|nh_farxz\d), NATIVE",
                         mapfile, re.M):
        out.append((int(m.group(1), 16), int(m.group(2), 16),
                    "xo" if m.group(3).startswith("farxo") else "xz"))
    return out


def routine_kind(routines, pc):
    for lo, hi, kind in routines:
        if lo <= pc < hi:
            return kind
    return None


def trace_points(mapfile):
    """{address: (space, register)}: where each translation routine holds the page"""
    pts = {}
    for n in range(1, 9):
        a = near(mapfile, "farxo%d" % n)
        if a is not None:
            pts[a + 10] = (n, "X")
        a = near(mapfile, "nh_farxz%d" % n)
        if a is not None:
            pts[a + 6] = (n, "A")
            pts[a + 2] = (n, "lo")      # sta __addr: the pointer's low byte in A
    pts[near(mapfile, "nh_far_page")] = (None, "X")
    return pts


def code_ranges(mapfile):
    """{bank or None: sorted [(start, end, name)]} from the map's NATIVE_CODE ranges"""
    out = collections.defaultdict(list)
    for m in re.finditer(r"^(--|[0-9a-f]{2}):([0-9a-f]{4}) - ([0-9a-f]{4}) : ([^,]+), NATIVE_CODE",
                         mapfile, re.M):
        bank = None if m.group(1) == "--" else int(m.group(1), 16)
        out[bank].append((int(m.group(2), 16), int(m.group(3), 16), m.group(4)))
    for b in out:
        out[b].sort()
    return out


def lookup(ranges, pc):
    if not ranges:
        return None
    i = bisect.bisect_right(ranges, (pc, 0x10000, "")) - 1
    if i >= 0 and ranges[i][0] <= pc < ranges[i][1]:
        return ranges[i][2]
    return None


def where(pc, bank, window, port01, ranges):
    """(function name, region) of one sample"""
    if 0x8000 <= pc < 0xC000:
        b = bank if bank < 64 else window
        name = lookup(ranges.get(b), pc)
        region = "cartridge bank" if b < 64 else "REU bank"
        return (name or "bank %d $%04x" % (b, pc & 0xff00)), region
    name = lookup(ranges.get(None), pc)
    if name:
        return name, "resident"
    if pc >= 0xE000 and port01 & 2:
        return "KERNAL ROM", "KERNAL"
    return "unmapped $%04x" % (pc & 0xff00), "other"


def category(name, region, pc):
    """the write-up's groups (docs/C64-PROFILE.md)"""
    if (name in ("nh_far_fault", "nh_far_dma", "nh_far_page", "farxzc")
            or name.startswith("nh_farxz") or name.startswith("farxo")):
        return "far data (faults, DMA, translation)"
    if name in ("draw", "rows", "s80_putca", "s80_color_cells", "s80_putc_at", "screen_rows"):
        return "80-column screen"
    if (name in ("nh_bankcall", "nh_map") or "@bankcall" in name or name.endswith("@proxy")
            or name.startswith("nh_setbank") or name.startswith("nh_stash")):
        return "bank calls"
    if pc == 0xFF48:
        # a 16 KB load stalls the CPU; the interrupt due meanwhile is taken as it ends, so a
        # frame boundary inside a load is sampled at the KERNAL's IRQ entry
        return "REU code bank loads (DMA)"
    if region == "KERNAL":
        return "KERNAL (interrupts)"
    if name == "sys_waitkey":
        return "waiting for keys"
    if region == "resident":
        return "resident other (runtime, libc, glue)"
    return "game code (banked)"


def report(a):
    d = json.load(open(a.data))
    ranges = code_ranges(open(os.path.join(d["build"], "nethack.map")).read())
    fn = collections.Counter()
    region = collections.Counter()
    groups = collections.Counter()
    for pc, b, w, p, n in d["counts"]:
        name, reg = where(pc, b, w, p, ranges)
        fn[(name, reg)] += n
        region[reg] += n
        groups[category(name, reg, pc)] += n
    if d.get("loads") is not None and "loads" in d:
        by = collections.Counter()
        kinds = collections.Counter()
        for k, o, nw, nm, n in d["loads"]:
            kinds[k] += n
            by[(k, nm if k == "call" else "%d->%d" % (o, nw))] += n
        nl = sum(kinds.values())
        print("%d REU code bank loads (%s):" % (nl, dict(kinds)))
        for (k, nm), n in by.most_common(a.top):
            print("  %-6s %-34s %6d %5.1f%%" % (k, nm, n, 100.0 * n / nl))
        return
    if d.get("callers"):
        by = collections.Counter()
        for pc, b, w, n in d["callers"]:
            by[where(pc, b, w, 0x37, ranges)[0]] += n
        nf = sum(by.values())
        if d.get("func"):
            print("%d calls of %s by caller:" % (nf, d["func"]))
            for name, n in by.most_common(a.top):
                print("  %-32s %6d %5.1f%%" % (name, n, 100.0 * n / nf))
            return
        print("%d far faults by the function that asked for the page:" % nf)
        for name, n in by.most_common(a.top):
            print("  %-32s %6d %5.1f%%" % (name, n, 100.0 * n / nf))
        bys = collections.Counter()
        for sp, pg, n in d["faults"]:
            bys[sp] += n
        print("  by space: %s; write-backs by space: %s" % (sorted(bys.items()), d["evicted"]))
        if a.page and d.get("page_callers"):
            want = tuple(int(v) for v in a.page.split(":"))
            on = collections.Counter()
            for sp, pg, pc, b, w, n in d["page_callers"]:
                if (sp, pg) == want:
                    on[where(pc, b, w, 0x37, ranges)[0]] += n
            print("  space %d page %d: %d faults, by the function that asked:"
                  % (want + (sum(on.values()),)))
            for name, n in on.most_common(a.top):
                print("    %-30s %6d" % (name, n))
        if not d["samples"]:
            return
    tot = d["samples"]
    secs = d["jiffies"] / 60.0
    print("%s: %d commands, %d samples, %.0f s of the C64's time, %d REU bank loads, far %s"
          % (d["log"], d["commands"], tot, secs, d["fetches"], d.get("far", {})))
    for g, n in groups.most_common():
        print("  %-40s %5.1f%%" % (g, 100.0 * n / tot))
    acc = 0
    for (name, reg), n in fn.most_common(a.top):
        acc += n
        print("  %-32s %-15s %5.1f%% (cum %5.1f%%)" % (name, reg, 100.0 * n / tot, 100.0 * acc / tot))
    if a.json:
        json.dump({"data": a.data, "samples": tot, "seconds": secs, "fetches": d["fetches"],
                   "regions": dict(region), "groups": dict(groups),
                   "functions": [[name, reg, n] for (name, reg), n in fn.most_common()]},
                  open(a.json, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("log")
    r.add_argument("build")
    r.add_argument("out")
    r.add_argument("--stop", type=int, help="only the first N logged commands")
    k = sub.add_parser("banks")
    k.add_argument("log")
    k.add_argument("build")
    k.add_argument("out")
    k.add_argument("--stop", type=int, help="only the first N logged commands")
    t = sub.add_parser("refs")
    t.add_argument("log")
    t.add_argument("build")
    t.add_argument("out")
    t.add_argument("--stop", type=int, help="only the first N logged commands")
    f = sub.add_parser("faults")
    f.add_argument("log")
    f.add_argument("build")
    f.add_argument("out")
    f.add_argument("--stop", type=int, help="only the first N logged commands")
    c = sub.add_parser("calls")
    c.add_argument("log")
    c.add_argument("build")
    c.add_argument("out")
    c.add_argument("--func", required=True, help="a resident function's name in the map")
    c.add_argument("--stop", type=int, help="only the first N logged commands")
    p = sub.add_parser("report")
    p.add_argument("data")
    p.add_argument("--top", type=int, default=40)
    p.add_argument("--json")
    p.add_argument("--page", help="SPACE:PAGE: who faulted on that page (a faults run's data)")
    a = ap.parse_args()
    report(a) if a.cmd == "report" else run(a)


if __name__ == "__main__":
    main()
