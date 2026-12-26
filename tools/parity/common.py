"""common.py - what tools/parity's scripts share: the host game as the reference plays it,
and the C128 and C64 games booted in VICE (ADR-0011).

The host game is build/host-clang-install (tools/host-build.sh --clang: clang evaluates a
call's arguments left to right, as Oscar64 does), run in a 25x80 pseudo-terminal with:
  - time() pinned to the C64's NH_FIXED_TIME (port/sys/c64/c64sys.c) and TZ=UTC;
  - srand48()/lrand48() from rngtrace.c, logging every draw and the generator's state;
  - no options file, so both games start from the compiled-in defaults;
  - for wizard mode, -D with wizpw.c's passwd lookups (Unix NetHack takes -D only from the
    WIZARD user), and in VICE flags.debug poked at "Who are you?".
Work files go in build/parity/.
"""
import os
import re
import shutil
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(ROOT, 'build', 'parity')
FIXED_TIME = 1795348800          # port/sys/c64/c64sys.c NH_FIXED_TIME
VICE = [sys.executable, os.path.join(ROOT, 'tools', 'vice.py')]
sys.path.insert(0, os.path.dirname(HERE))
import vice as vm  # noqa: E402


def fixed_time():
    m = re.search(r'#define NH_FIXED_TIME\s+(\d+)', open(os.path.join(ROOT, 'port', 'sys', 'c64', 'c64sys.c')).read())
    return int(m.group(1)) if m else FIXED_TIME


def lib(name, source=None):
    """build/parity/NAME.so from tools/parity/NAME.c (or SOURCE text), rebuilt when older"""
    os.makedirs(WORK, exist_ok=True)
    so = os.path.join(WORK, name + '.so')
    c = os.path.join(WORK, name + '.c') if source else os.path.join(HERE, name + '.c')
    if source and (not os.path.exists(c) or open(c).read() != source):
        open(c, 'w').write(source)
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(c):
        subprocess.run(['gcc', '-shared', '-fPIC', '-O2', '-o', so, c, '-ldl'], check=True)
    return so


def host_game(tag, wizard=False, name=None, install='host-clang-install', gdb_script=None):
    """(program, args, env, rng log path) for a fresh host game in build/parity/TAG/"""
    src = os.path.join(ROOT, 'build', install)
    if not os.path.exists(os.path.join(src, 'nethackdir', 'nethack')):
        sys.exit('no %s: run tools/host-build.sh --clang' % src)
    base = os.path.join(WORK, tag)
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base)
    inst = os.path.join(base, 'inst')
    shutil.copytree(src, inst, symlinks=True)
    gd = os.path.join(inst, 'nethackdir')
    for d, _, fs in os.walk(os.path.join(gd, 'save')):
        for f in fs:
            os.remove(os.path.join(d, f))
    home = os.path.join(base, 'home')
    os.makedirs(home)
    t = fixed_time()
    pre = [lib('clock', '#include <time.h>\ntime_t time(time_t *t) { if (t) *t = %d; return %d; }\n' % (t, t)),
           lib('rngtrace')]
    if wizard:
        pre.append(lib('wizpw'))
    name = name or ('wizard' if wizard else 'Agent')
    rnglog = os.path.join(base, 'draws.txt')
    env = {'PATH': os.environ['PATH'], 'TERM': 'vt100', 'HOME': home, 'USER': name, 'TZ': 'UTC',
           'LD_PRELOAD': ':'.join(pre), 'NH_RNG_LOG': rnglog, 'LINES': '25', 'COLUMNS': '80'}
    prog, args = os.path.join(gd, 'nethack'), ['-d', gd] + (['-D'] if wizard else []) + ['-u', name]
    if gdb_script:
        prog, args = 'gdb', ['-q', '-nx', '-x', os.path.abspath(gdb_script), '--args', prog] + args
    return prog, args, env, rnglog


def last_draw(rnglog):
    """[number, state] of the last draw logged, or None"""
    try:
        with open(rnglog, 'rb') as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 300))
            line = fh.read().decode().strip().split('\n')[-1].split()
            return [int(line[0]), line[1]]
    except (OSError, IndexError, ValueError):
        return None


def vice(*a):
    return subprocess.run(VICE + list(a), capture_output=True, text=True, cwd=ROOT).stdout


def boot_c128(build, reu_copy):
    """x128, headless at warp, BUILD's program, cartridge and a copy of its REU image"""
    vice('quit')
    time.sleep(1)
    shutil.copyfile(os.path.join(build, 'nethack.reu'), reu_copy)
    sys.path.insert(0, os.path.join(ROOT, 'tests', 'spikes'))
    import run_c128
    subprocess.run(VICE + ['launch', '--prg', os.path.join(build, 'nethack.prg'), '--reu', '4096',
                           '--reuimage', reu_copy, '--headless', '--warp', '--'] + run_c128.rom_args() +
                   ['-cartmd128', os.path.join(build, 'nethack.md128')] +
                   # REU_WRITE=1: the copy gets the REU's contents back when x128 quits, for
                   # reading far data (with the page cache, nh_tlb and nh_frames, from RAM)
                   (['-reuimagerw'] if os.environ.get('REU_WRITE') else []),
                   capture_output=True, cwd=ROOT, env=dict(os.environ, VICE='x128'))


def is_c64(build):
    return os.path.isfile(os.path.join(build, 'nethack.crt'))


def symbols(build):
    """from BUILD's nethack.map: sys_waitkey's range, nh_rng_x, nh_bank, flags, moves"""
    m = open(os.path.join(build, 'nethack.map')).read()

    def near(name):
        mm = re.search(r'^--:([0-9a-f]{4}) - ([0-9a-f]{4}) : %s,' % name, m, re.M)
        return int(mm.group(1), 16) if mm else None

    if is_c64(build):
        # sys_waitkey lives in resident code on the C64. Check that the labels
        # used for the shadow and data belong to the same link as the map.
        labels = vm.load_labels(os.path.join(build, 'nethack.lbl'))
        wk = re.search(r'^--:([0-9a-f]{4}) - ([0-9a-f]{4}) : sys_waitkey, NATIVE', m, re.M)
        if not wk or 's80_text' not in labels or any(
                name not in labels or labels[name] != near(name)
                for name in ('sys_waitkey', 'nh_rng_x', 'flags')):
            sys.exit('missing or inconsistent C64 symbols in %s/nethack.lbl and .map' % build)
        return {'waitkey': (labels['sys_waitkey'], int(wk.group(2), 16)), 'rng': labels['nh_rng_x'],
                'bank': near('nh_bank'), 'flags': labels['flags'], 'moves': near('moves')}

    wk = re.search(r'^[0-9a-f]{2}:([0-9a-f]{4}) - ([0-9a-f]{4}) : sys_waitkey, NATIVE', m, re.M)
    return {'waitkey': (int(wk.group(1), 16), int(wk.group(2), 16)), 'rng': near('nh_rng_x'),
            'bank': near('nh_bank'), 'flags': near('flags'), 'moves': near('moves')}


def self_starting(crt):
    """True if the cartridge has tools/bank/c64_boot.py's start: a reset vector at the
    end of bank 0's ROMH."""
    import struct
    image = open(crt, 'rb').read()
    p = 64
    while p + 16 <= len(image):
        plen, bank, addr, size = struct.unpack('>I2xHHH', image[p + 4:p + 16])
        if plen < 16:
            sys.exit('%s: a malformed CHIP packet' % crt)
        if bank == 0 and addr == 0xA000 and size == 0x2000:
            return image[p + 16 + 0x1FFC:p + 16 + 0x1FFE] != b'\0\0'
        p += plen
    return False


def boot_c64(build, reu_copy, extra=()):
    """Start the cartridge: its own start if it has one (c64_boot.py), else the KERNAL
    with EasyFlash disabled, then the monitor loads and enters the resident PRG."""
    port = int(os.environ.get('VICE_PORT', vm.DEFAULT_PORT))
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((vm.HOST, port))
        except OSError as err:
            sys.exit('choose a free VICE_PORT: %s' % err)
    build = os.path.abspath(build)
    os.makedirs(WORK, exist_ok=True)
    shutil.copyfile(os.path.join(build, 'nethack.reu'), reu_copy)
    crt = os.path.join(build, 'nethack.crt')
    if self_starting(crt):
        start = ['+easyflashjumper']
    else:
        mon = os.path.splitext(reu_copy)[0] + '.mon'
        with open(mon, 'w') as f:
            # nh_map assumes bank switching is enabled before Oscar64 startup.
            f.write('load "%s" 0\n> de02 87\ng 080d\n' % os.path.join(build, 'nethack.prg'))
        start = ['-easyflashjumper', '-initbreak', 'ready', '-moncommands', mon]
    subprocess.run(VICE + ['launch', '--vice', 'x64sc', '--crt', crt,
                           '--reu', '4096', '--reuimage', reu_copy, '--headless', '--warp', '--',
                           '+easyflashcrtwrite'] + start + list(extra)
                   + (['-reuimagerw'] if os.environ.get('REU_WRITE') else []),
                   cwd=ROOT, check=True)
    subprocess.run(VICE + ['wait-text', '--timeout', '280', 'Who are you'],
                   stdout=subprocess.DEVNULL, cwd=ROOT, check=True)
