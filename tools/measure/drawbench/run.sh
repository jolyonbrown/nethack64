#!/bin/sh
# run.sh CANDIDATE.c - check and time a draw_new() against screen80.c's draw() (drawbench.c)
set -e
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
cand=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
out=${DRAWBENCH_OUT:-$root/build/drawbench}
mkdir -p "$out"
cp "$cand" "$out/candidate.c"
OSCAR64=${OSCAR64:-oscar64}
# twice: the check set (any input) must match; the play set (the game's calls) must match too
# and is the one timed. The cycle profile names each function.
for mode in check play; do
  flag=; [ $mode = play ] && flag=-dDRAWBENCH_PLAY
  (ulimit -v 3000000; cd "$out" && "$OSCAR64" -Os -i="$root/build/gen" -i="$root/src/hal" -i="$out" \
      $flag -ep -o=drawbench.prg "$here/drawbench.c") > "$out/run-$mode.log" 2>&1 || {
    status=$?; cat "$out/run-$mode.log"; exit $status; }
  printf '%s: ' $mode; grep -E "SAME|DIFFERENT" "$out/run-$mode.log"
done
cp "$out/run-play.log" "$out/run.log"
python3 - "$out" <<'PY'
import re, sys
out = sys.argv[1]
log = open(out + "/run.log").read()
cyc = {m.group(1): int(m.group(2)) for m in re.finditer(r"^ *\d+ : (\w+) : (\d+)$", log, re.M)}
size = {}
for m in re.finditer(r"^([0-9a-f]{4}) - ([0-9a-f]{4}) : (\w+), ", open(out + "/drawbench.map").read(), re.M):
    size[m.group(3)] = int(m.group(2), 16) - int(m.group(1), 16)
n = 4000
own = sum(v for k, v in size.items() if k == "draw_new" or k.startswith("dn_"))
dn_cyc = sum(v for k, v in cyc.items() if k == "draw_new" or k.startswith("dn_"))
print("reference: %.1f cycles a call, %d bytes" % (cyc.get("draw", 0) / n, size.get("draw", 0)))
print("candidate: %.1f cycles a call, %d bytes (draw_new and dn_*: %s)" % (
    dn_cyc / n, own, ", ".join("%s %d" % (k, v) for k, v in sorted(size.items())
                                if k == "draw_new" or k.startswith("dn_"))))
PY
