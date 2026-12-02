#!/usr/bin/env python3
"""brk.py BUILD KEYS ADDR[:NAME] ...: with BUILD's game running in x128, stop at each ADDR
(a checkpoint that stops) while KEYS are typed; at each stop print the bank (nh_bank), the
turn (moves), the 6502 stack's first return addresses and the zero-page parameters $0d-$10,
then go on. Ends when no stop comes for 5 seconds.

For the generator, ADDR is lrand48's stub (lrand48@bankcall in the map): each draw's caller
is the second return address, in the bank shown. Stops are handled as the binary monitor's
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
    v = vm.Vice()
    cps = {}
    for arg in sys.argv[3:]:
        ad, _, name = arg.partition(':')
        ad = int(ad, 16)
        _, rb = v.cmd(vm.CMD_CHECKPOINT_SET, struct.pack('<HHBBBB', ad, ad, 1, 1, 4, 0))
        cps[struct.unpack('<I', rb[:4])[0]] = (ad, name or '%04x' % ad)
    v.resume()
    v.keys(keys)
    v.sock.settimeout(5.0)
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
        moves = struct.unpack('<I', v.mem_get(sym['moves'], 4))[0]
        zp = v.mem_get(0x0d, 4)
        name = next((nm for ad, nm in cps.values() if ad == pc), '%04x' % pc)
        n += 1
        print('%3d %-12s bank %3d  T%-6d rets %s  $0d-$10 %s' % (n, name, bank, moves, rets, zp.hex(' ')),
              flush=True)
        v.resume()
        v.sock.settimeout(5.0)
    v.sock.settimeout(10.0)
    for c in cps:
        v.cmd(0x13, struct.pack('<I', c))           # checkpoint delete
    v.resume()
    print('%d stops' % n)


if __name__ == '__main__':
    main()
