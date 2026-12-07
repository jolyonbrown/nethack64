#!/usr/bin/env python3
"""brk.py BUILD KEYS ADDR[:NAME] ...: with BUILD's game running in x128, stop at each ADDR
(a checkpoint that stops) while KEYS are typed; at each stop print the bank (nh_bank), the
turn (moves), the 6502 stack's first words read as return addresses ("rets"), the zero-page
parameters $0d-$10, the stack pointer and the stack's first 16 bytes, then go on. Ends when
no stop comes for 5 seconds.

"rets" is only right where no bank call is on the stack. At the entry of a function reached
through nh_bankcall (lrand48 at its bank address, say) the stack holds: the return into
nh_bankcall (2 bytes), the bank the caller had mapped (1 byte), then the caller's return
address (2 bytes), and so on outwards; a caller in common code (rn2 at $d20b) returns to a
function in that bank. --watch=START-END (hex) stops after each store into START..END (named by the PC after the
store: a write that lands in the wrong far page, 2026-12-07); --dump=ADDR:LEN (hex) adds memory to each stop, --deref=ZP:LEN the memory at the pointer in ZP, --far=TLB:ADDR:LEN far data
at ADDR read through the far space's page table at TLB (one byte a page; space 7's is at
$0d80 + page in fc80), if its page is in RAM. ADDR:NAME:BANK
stops only with that bank mapped (code in the bank window); BRK_QUIET sets the seconds
without a stop that end the run (default 5); BRK_HOLD=NAME ends it at the first stop named
NAME and leaves the machine stopped there, for tools/vice.py mem (and, with common.py's
REU_WRITE, quit to get the REU's contents). Stops are handled as the binary monitor's
events: a checkpoint does not hang the monitor so long as they are read (2026-12-01).
"""
import os
import socket
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import common  # noqa: E402
import vice as vm  # noqa: E402


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    sym = common.symbols(sys.argv[1])
    keys = sys.argv[2].encode().decode('unicode_escape')
    dumps = [tuple(int(x, 16) for x in d[7:].split(':')) for d in sys.argv[3:] if d.startswith('--dump=')]
    derefs = [tuple(int(x, 16) for x in d[8:].split(':')) for d in sys.argv[3:] if d.startswith('--deref=')]
    fars = [tuple(int(x, 16) for x in d[6:].split(':')) for d in sys.argv[3:] if d.startswith('--far=')]
    derefs += [(-1,) + f for f in fars]
    watches = [tuple(int(x, 16) for x in d[8:].split('-')) for d in sys.argv[3:] if d.startswith('--watch=')]
    sys.argv[3:] = [d for d in sys.argv[3:] if not d.startswith(('--dump=', '--deref=', '--far=', '--watch='))]
    v = vm.Vice(int(os.environ.get('VICE_PORT', vm.DEFAULT_PORT)))   # as replay.py's
    cps = {}
    quiet = float(os.environ.get('BRK_QUIET', '5'))
    for arg in sys.argv[3:]:
        ad, _, rest = arg.partition(':')
        name, _, bank = rest.partition(':')
        ad = int(ad, 16)
        _, rb = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack('<HHBBBB', ad, ad, 1, 1, 4, 0))
        cps[struct.unpack('<I', rb[:4])[0]] = (ad, name or '%04x' % ad, int(bank) if bank else None)
    for w in watches:                   # store watchpoints: the stop's name is the PC after the store
        _, rb = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack('<HHBBBB', w[0], w[-1], 1, 1, 2, 0))
        cps[struct.unpack('<I', rb[:4])[0]] = (-1, 'watch', None)
    # Keys go in eight at a time (the KERNAL's buffer holds ten), the next chunk only once the
    # machine has been quiet for BRK_GAP seconds: vice.py's keys() would read the monitor
    # between chunks, throw away the stops that came meanwhile and resume, so the first
    # draws of a long command went unrecorded (w5 command 1,516: 10 of them, 2026-12-06).
    gap = float(os.environ.get('BRK_GAP', '1'))
    data = vm.ascii_to_petscii(keys)
    chunks = [data[i:i + 8] for i in range(0, len(data), 8)] or [b'']
    v.resume()
    n, name, held = 0, None, False
    for ci, chunk in enumerate(chunks):
        if chunk:
            v.cmd(vm.CMD_KEYBOARD_FEED, bytes([len(chunk)]) + chunk)
            v.resume()
        n, name, held = stops(v, sym, cps, dumps, derefs, n, quiet if ci == len(chunks) - 1 else gap)
        if held:
            break
    v.sock.settimeout(10.0)
    for c in cps:
        v.cmd(0x13, struct.pack('<I', c))           # checkpoint delete
    if not held:
        v.resume()
    print('%d stops' % n)


def stops(v, sym, cps, dumps, derefs, n, quiet):
    """print each stop until none comes for QUIET seconds; (count, last name, held)"""
    name = None
    v.sock.settimeout(quiet)
    while True:
        try:
            rtype, _, rid, _ = v._read_response()
        except (socket.timeout, TimeoutError):
            break
        if rid != vm.EVENT_ID or rtype != 0x62:          # not a "stopped" event
            continue
        v.sock.settimeout(10.0)
        r = v.registers()
        sp, pc = r.get('SP', 0), r.get('PC', 0)
        st = v.mem_get(0x100 + sp + 1, 16)
        rets = ' '.join('%04x' % ((st[i] | st[i + 1] << 8) + 1) for i in range(0, 8, 2))
        bank = v.mem_get(sym['bank'], 1)[0]
        want = [b for ad, nm, b in cps.values() if ad == pc]
        if want and want[0] is not None and want[0] != bank:
            v.resume()                  # another bank's code at this address
            v.sock.settimeout(quiet)
            continue
        moves = struct.unpack('<I', v.mem_get(sym['moves'], 4))[0]
        zp = v.mem_get(0x0d, 4)
        name = next((nm for ad, nm, b in cps.values() if ad == pc), '%04x' % pc)
        extra = ' '.join('%04x: %s' % (ad, v.mem_get(ad, ln).hex(' ')) for ad, ln in dumps)
        for d in derefs:
            if d[0] == -1:                  # --far: through the space's page table, if cached
                _, tlb, fa, ln = d
                f = v.mem_get(tlb + (fa >> 8), 1)[0]
                extra += ' far %04x: %s' % (fa, v.mem_get(f << 8 | fa & 0xff, ln).hex(' ') if f else 'not cached')
                continue
            zpa, ln = d
            pz = v.mem_get(zpa, 2)
            pa = pz[0] | pz[1] << 8
            extra += ' (%02x)=%04x: %s' % (zpa, pa, v.mem_get(pa, ln).hex(' '))
        n += 1
        print('%3d %-12s bank %3d  T%-6d rets %s  $0d-$10 %s %s  sp %02x stack %s  a %02x y %02x' % (
            n, name, bank, moves, rets, zp.hex(' '), extra, sp, st.hex(' '), r.get('A', 0), r.get('Y', 0)), flush=True)
        if name == os.environ.get('BRK_HOLD'):
            return n, name, True
        v.resume()
        v.sock.settimeout(quiet)
    return n, name, False


if __name__ == '__main__':
    main()
