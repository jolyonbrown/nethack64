#!/usr/bin/env python3
"""record.py BUILD LOG OUT.mp4 [--cmds N] [--delay S] [--vf FILTERS]: a video of a host.py game
played on the C128. x128 runs at real speed (no warp); BUILD's game boots, LOG's keys are typed
one command at a time with --delay seconds between them (host.py's 'v' sync keys left out, so
the version line stays off the screen), and the VDC display goes to OUT.mp4 through ffmpeg.

Every binary-monitor command stops the emulator, so frames are stamped with emulated time
(the wall time the emulator ran, its pauses left out): the video shows the C128's own speed.
At the end the generator's state is printed beside the host's, as a check that leaving the
'v' keys out changed nothing. Needs VICE_PORT, ffmpeg (libx264) and numpy.

The video of 2026-12-10 (n5 on fc90):
  VICE_PORT=6502 tools/parity/record.py build/bank-c128-fc90 build/parity/n5.json n5.mp4 \
      --cmds 700 --delay 0.4 --vf "crop=672:216:96:34,scale=1344:864:flags=neighbor,..."
(the crop keeps the 80x25 text area of x128's 856x288 VDC picture; the rest of the chain
added a caption with drawtext)."""
import argparse, json, os, shutil, subprocess, sys, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'parity'))
sys.path.insert(0, os.path.join(ROOT, 'tests', 'spikes'))
import vice as V          # noqa: E402
import common             # noqa: E402
import run_c128           # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('build'); ap.add_argument('log'); ap.add_argument('out')
ap.add_argument('--cmds', type=int, default=60)
ap.add_argument('--delay', type=float, default=0.6, help='emulated seconds between commands')
ap.add_argument('--fps', type=float, default=8, help='captures per emulated second')
ap.add_argument('--times', help='write per-command timings (JSON) here')
ap.add_argument('--vf', help='ffmpeg filter chain for the frames')
a = ap.parse_args()

port = int(os.environ['VICE_PORT'])
reu = os.path.join(common.WORK, 'record-%d.reu' % port)
shutil.copyfile(os.path.join(a.build, 'nethack.reu'), reu)
subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'vice.py'), 'quit'], capture_output=True)
time.sleep(1)
subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'vice.py'), 'launch',
                '--prg', os.path.join(a.build, 'nethack.prg'), '--reu', '4096', '--reuimage', reu,
                '--headless', '--'] + run_c128.rom_args() + ['-cartmd128', os.path.join(a.build, 'nethack.md128')],
               check=True, capture_output=True, cwd=ROOT, env=dict(os.environ, VICE='x128'))
for _ in range(100):
    try:
        v = V.Vice(port); break
    except OSError:
        time.sleep(0.1)
sym = common.symbols(a.build)
lo, hi = sym['waitkey']

emu = 0.0
v.resume(); running = time.time()


def stop():
    global emu
    emu += time.time() - running


def go():
    global running
    v.resume(); running = time.time()


stop()
dw, dh, xo, yo, iw, ih, px = v.display(False)
pal = np.array([list(c)[:3] for c in v.palette(False)], dtype=np.uint8)
go()
ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                       '-s', '%dx%d' % (iw, ih), '-r', '25', '-i', '-',
                       '-vf', a.vf or 'scale=%d:%d:flags=neighbor' % (iw * 2, ih * 4),
                       '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-preset', 'slow', a.out],
                      stdin=subprocess.PIPE)
written = 0
last = None


def emit(frame):
    global written, last
    if last is not None:
        while written / 25.0 < emu:
            ff.stdin.write(last); written += 1
    last = frame


def tick():
    """one capture: the frame, and whether the game waits for a key"""
    stop()
    dw, dh, xo, yo, iw_, ih_, px = v.display(False)
    idle = v.mem_get(0xd0, 1)[0] == 0 and lo <= v.registers().get('PC', -1) < hi
    go()
    buf = np.frombuffer(px.ljust(dw * dh, b'\0'), dtype=np.uint8).reshape(dh, dw)
    emit(pal[buf[yo:yo + ih, xo:xo + iw] % len(pal)].tobytes())
    return idle


def text():
    stop()
    d = v.vdc_read(0, 2000)
    go()
    return ''.join(chr(b) if 32 <= b < 127 else ' ' for b in d)


def feed(s):
    data = V.ascii_to_petscii(s)
    for i in range(0, len(data), 8):
        stop(); v.cmd(V.CMD_KEYBOARD_FEED, bytes([len(data[i:i + 8])]) + data[i:i + 8]); go()
        wait(0.15)


def wait(sec):
    t = emu + (time.time() - running) + sec
    while emu + (time.time() - running) < t:
        time.sleep(min(1.0 / a.fps, max(0.0, t - emu - (time.time() - running))))
        tick()


def until_idle(limit=900):
    seen, t0 = 0, emu
    while emu - t0 < limit:
        time.sleep(1.0 / a.fps)
        seen = seen + 1 if tick() else 0
        if seen >= 3:
            return True
    return False


t0 = emu
while 'Who are you' not in text():
    wait(0.5)
boot = emu - t0
print('boot to "Who are you?": %.1f s emulated' % boot, flush=True)
wait(1.5)
feed('Agent\n')
log = json.load(open(a.log))['log']
times = []
for i, e in enumerate(log[:a.cmds]):
    if not until_idle():
        print('command %d: no key wait' % i); break
    wait(a.delay)
    if e.get('eof'):
        stop(); st = ''.join('%02x' % b for b in reversed(v.mem_get(sym['rng'], 6))); go()
        print('before the last command: C128 %s, host %s' % (st, log[i - 1]['rng'][1]), flush=True)
        feed(e['keys'].replace('v', ''))
        wait(30)
        print('end of game; screen:', text()[:160], flush=True)
        break
    keys = e['keys'][:4] + e['keys'][4:].replace('v', '') if i == 0 else e['keys'].replace('v', '')
    if not keys:
        continue
    t = emu
    feed(keys)
    until_idle()
    times.append((i, keys, round(emu - t - 0.15 * ((len(keys) + 7) // 8), 2)))
    print(times[-1], flush=True)
wait(3)
stop()
rng = ''.join('%02x' % b for b in reversed(v.mem_get(sym['rng'], 6)))
print('generator state at the end: C128 %s, host %s' % (rng, log[min(a.cmds, len(log)) - 1].get('rng', [None, None])[1]))
v.quit()
ff.stdin.close(); ff.wait()
if a.times:
    json.dump({'boot': boot, 'cmds': times}, open(a.times, 'w'))
print('wrote %s, %.0f s' % (a.out, written / 25.0))
