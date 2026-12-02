#!/usr/bin/env python3
"""brk.py BUILD KEYS ADDR[:NAME] ...: with BUILD's game running in x128, stop at each ADDR
(a checkpoint that stops) while KEYS are typed; at each stop print the bank (nh_bank), the
turn (moves), the 6502 stack's first return addresses and the zero-page parameters $0d-$10,
then go on. Ends when no stop comes for 5 seconds.

For the generator, ADDR is lrand48's stub (lrand48@bankcall in the map): each draw's caller
is the second return address, in the bank shown. --dump=ADDR:LEN (hex) adds memory to each stop, --deref=ZP:LEN the memory at the pointer in ZP. ADDR:NAME:BANK
stops only with that bank mapped (code in the bank window); BRK_QUIET sets the seconds
without a stop that end the run (default 5). Stops are handled as the binary monitor's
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
    sys.argv[3:] = [d for d in sys.argv[3:] if not d.startswith('--dump=') and not d.startswith('--deref=')]
    v = vm.Vice()
    cps = {}
    quiet = float(os.environ.get('BRK_QUIET', '5'))
    for arg in sys.argv[3:]:
        ad, _, rest = arg.partition(':')
        name, _, bank = rest.partition(':')
        ad = int(ad, 16)
        _, rb = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack('<HHBBBB', ad, ad, 1, 1, 4, 0))
        cps[struct.unpack('<I', rb[:4])[0]] = (ad, name or '%04x' % ad, int(bank) if bank else None)
    v.resume()
    v.keys(keys)
    v.sock.settimeout(quiet)
    n = 0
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
        st = v.mem_get(0x100 + sp + 1, 8)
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
        for zpa, ln in derefs:
            pz = v.mem_get(zpa, 2)
            pa = pz[0] | pz[1] << 8
            extra += ' (%02x)=%04x: %s' % (zpa, pa, v.mem_get(pa, ln).hex(' '))
        n += 1
        print('%3d %-12s bank %3d  T%-6d rets %s  $0d-$10 %s %s' % (n, name, bank, moves, rets, zp.hex(' '),
                                                                     extra), flush=True)
        v.resume()
        v.sock.settimeout(quiet)
    v.sock.settimeout(10.0)
    for c in cps:
        v.cmd(0x13, struct.pack('<I', c))           # checkpoint delete
    v.resume()
    print('%d stops' % n)


if __name__ == '__main__':
    main()
