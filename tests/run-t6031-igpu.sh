#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# T6031 I-GPU invariant and four-pipe dcpext handoff, with negative controls.
#
#   sh tests/run-t6031-igpu.sh <adt-allowlist.txt> [kernel-j5x6c.dtb...]
#   T6031_EXPECT_PIPES=4 sh tests/run-t6031-igpu.sh <allow> <t6031-j516c.dtb>
#
# Runs tests/run-t6031-handoff.sh's igpu-matrix, dispext-fail-soft and no-dcpext0 scenarios on
# tests/t6031-j516c-handoff.dts and on every kernel device tree given (J514C and J516C roots,
# chosen.asahi,t6031-dispext absent/0/1, switches from the real dt_set_m3_defaults()). Then, on a
# copy of the tree, each production mutation below must make them fail: the matrix would not
# notice a lost J514C GPU default, a GPU refused on J514C, a dcpext reservation without no-map or
# a display DART taken over with a stray entry in its table.
set -eu
abs_path() {
    case "$1" in
        /*) printf '%s\n' "$1" ;;
        *) printf '%s/%s\n' "$(cd -- "$(dirname -- "$1")" && pwd)" "$(basename -- "$1")" ;;
    esac
}
allow=${1:?usage: run-t6031-igpu.sh <adt-allowlist.txt> [kernel.dtb...]}
shift
allow=$(abs_path "$allow")
i=0
count=$#
while [ "$i" -lt "$count" ]; do
    arg=$(abs_path "$1")
    shift
    set -- "$@" "$arg"
    i=$((i + 1))
done
cd "$(dirname "$0")/.."
root=$(pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
fail=0
# The four-pipe expectation is a kernel device tree's: the ADT fixture has no clean dcpext pipe and
# the negative controls must fail on their own check, so neither ever sees it.
expect=${T6031_EXPECT_PIPES:-}
unset T6031_EXPECT_PIPES

matrix() { # matrix <tree root> <label> [dtb] [expected pipes]
    out="$tmp/out-$2"
    mkdir -p "$out"
    if T6031_DTB=${3:-} T6031_EXPECT_PIPES=${4:-} T6031_OUT="$out" sh "$1/tests/run-t6031-handoff.sh" "$allow" \
        igpu-matrix dispext-fail-soft no-dcpext0 > "$tmp/$2.log" 2>&1; then
        return 0
    fi
    return 1
}

for dtb in "" "$@"; do
    label=$(basename "${dtb:-fixture}" .dtb)
    if matrix "$root" "$label" "$dtb" "${dtb:+$expect}"; then
        n=$(grep -ch '^ok ' "$tmp/out-$label"/*.txt | paste -sd+ | bc)
        echo "PASS igpu $label: $n checks"
        grep -h '^pipes: J51[46]C dispext=1:' "$tmp/out-$label/igpu-matrix.txt" | sed 's/^/  /'
    else
        fail=1
        echo "FAIL igpu $label"
        grep -h '^FAIL\|UNGUARDED' "$tmp/out-$label"/*.txt "$tmp/$label.log" 2>/dev/null | head -20
    fi
done

# Negative controls: each mutation of the production sources must fail the matrix.
mutdtb=${1:-}
mutate() { # mutate <name> <file> <python old> <python new> <needs dcpext dtb: 0|1>
    name=$1 file=$2 old=$3 new=$4 needs=$5
    if [ "$needs" = 1 ] && [ -z "$mutdtb" ]; then
        echo "SKIP negative control $name: needs a kernel tree with dcpext0..3"
        return 0
    fi
    copy="$tmp/mut-$name"
    mkdir -p "$copy/rust"
    cp -r "$root/src" "$root/tests" "$copy/"
    cp -r "$root/rust/src" "$copy/rust/"
    find "$root" -maxdepth 1 -type f -exec cp {} "$copy/" \;
    python3 -I - "$copy/$file" "$old" "$new" <<'PYEOF'
import sys
path, old, new = sys.argv[1], sys.argv[2].encode().decode('unicode_escape'), sys.argv[3].encode().decode('unicode_escape')
text = open(path).read()
if text.count(old) != 1:
    sys.exit('stale mutation anchor in %s: %r' % (path, old))
open(path, 'w').write(text.replace(old, new))
PYEOF
    if matrix "$copy" "mut-$name" "$mutdtb"; then
        fail=1
        echo "FAIL negative control $name: survived"
    else
        # Killed only by a failed check: a broken build of the copy proves nothing.
        why=$(grep -h '^FAIL ' "$tmp/out-mut-$name"/*.txt 2>/dev/null | head -1)
        if [ -n "$why" ]; then
            echo "PASS negative control $name: $why"
        else
            fail=1
            echo "FAIL negative control $name: no check failed (build error?)"
            tail -5 "$tmp/mut-$name.log"
        fi
    fi
    rm -rf "$copy"
}

mutate j514c-gpu-default src/kboot.c \
    'm3_max_boards[] = {"apple,j514c", "apple,j516c", NULL};' \
    'm3_max_boards[] = {"apple,j516c", NULL};' 0
mutate t6031-gpu-switch-dropped src/kboot.c \
    'm3_max_switches[] = {"asahi,t6031-dcp", "asahi,t6031-gpu", NULL};' \
    'm3_max_switches[] = {"asahi,t6031-dcp", NULL};' 0
mutate j514c-gpu-board-refused src/kboot_t6031.c \
    '(!fdt_node_check_compatible(dt, 0, "apple,j514c") ||' '(0 ||' 0
mutate dcpext-resv-without-no-map src/kboot_display_handoff.c \
    'err = fdt_setprop_empty(dt, node, "no-map");' 'err = 0;' 1
mutate dispext-stray-entry-accepted src/kboot_display_handoff.c \
    'if (read64(root + 8 * n))\n                return -1;' \
    'if (0 && read64(root + 8 * n))\n                return -1;' 1

[ $fail = 0 ] && echo "T6031 I-GPU: every tree passes, every negative control fails"
exit $fail
