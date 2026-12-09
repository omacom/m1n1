#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build a binary ADT, in the layout aura's ADT reader (rust/src/adt.rs) walks, from the
allowlist an aurora-adt-extract report prints (adt-allowlist.txt), for tests/t6031_host.c.

    t6031_adt.py <adt-allowlist.txt> <out.adt>

Every node and property of the allowlist is kept as it is. The allowlist leaves out a few things
the T6031 handoff reads; those are added with synthetic values, each listed on stdout with
"synthetic:". This Mac's values stay in the allowlist file; nothing is written into the tree.
"""
import re
import struct
import sys

PROP = re.compile(r'^  (\S+) \[(\d+)\] = (.*)$')
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')

# Synthetic values for what the allowlist does not carry
DRAM_BASE = 0x100_0000_0000
DRAM_SIZE = 0xC_0000_0000          # 48 GiB, as this Mac has
# One image for dcp and dcpext0-3 (the ADT gives them one text segment), one for gfx and pmp
SYNTH_UUID = {
    "gfx-asc/iop-gfx-nub0": "5E5E5E5E-0000-4000-8000-000000000001",
    "dcp/iop-dcp-nub": "5E5E5E5E-0000-4000-8000-000000000002",
    "dcpext0/iop-dcpext0-nub": "5E5E5E5E-0000-4000-8000-000000000002",
    "dcpext1/iop-dcpext1-nub": "5E5E5E5E-0000-4000-8000-000000000002",
    "dcpext2/iop-dcpext2-nub": "5E5E5E5E-0000-4000-8000-000000000002",
    "dcpext3/iop-dcpext3-nub": "5E5E5E5E-0000-4000-8000-000000000002",
    "pmp/iop-pmp-nub": "5E5E5E5E-0000-4000-8000-000000000003",
}
# carveout-memory-map region ids for the dcp segments other than __OS_LOG (T6030's numbering)
SYNTH_REGION_IDS = [49, 50, None, 57, 94, 95, 14, 157]


def value_bytes(size, text, where):
    text = text.strip()
    if text.startswith("<"):
        words = text.strip("<>").split()
        data = struct.pack("<%dI" % len(words), *(int(w, 16) for w in words))
    elif text.startswith('"'):
        parts = [s.encode() for s in STRING.findall(text)]
        data = b"\0".join(parts) + b"\0"
        if len(data) < size:
            data += b"\0" * (size - len(data))
    else:
        raise SystemExit("%s: cannot read value %r" % (where, text[:40]))
    if len(data) != size:
        raise SystemExit("%s: %d bytes, the allowlist says %d" % (where, len(data), size))
    return data


def parse(path):
    nodes, order, cur, pending = {}, [], None, None

    def flush():
        nonlocal pending
        if pending:
            name, size, text = pending
            nodes[cur].append((name, value_bytes(size, text, "%s %s" % (cur, name))))
        pending = None

    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("#") or not line.strip():
            continue
        if line.startswith("/"):
            flush()
            cur = line.strip()
            nodes.setdefault(cur, [])
            order.append(cur)
            continue
        m = PROP.match(line)
        if m:
            flush()
            pending = [m.group(1), int(m.group(2)), m.group(3)]
        elif pending and line.startswith("      "):
            pending[2] += " " + line.strip()
        else:
            raise SystemExit("cannot read line %r" % line[:60])
    flush()
    return nodes, order


def getprop(nodes, path, name):
    for n, v in nodes.get(path, []):
        if n == name:
            return v
    return None


def setprop(nodes, order, path, name, data, why):
    if path not in nodes:
        nodes[path] = []
        order.append(path)
    nodes[path] = [(n, v) for n, v in nodes[path] if n != name] + [(name, data)]
    print("synthetic: %s %s (%s)" % (path, name, why))


def synthesize(nodes, order):
    u64 = lambda v: struct.pack("<Q", v)
    u32 = lambda v: struct.pack("<I", v)
    setprop(nodes, order, "/chosen", "name", b"chosen\0", "not in the allowlist")
    setprop(nodes, order, "/chosen", "dram-base", u64(DRAM_BASE), "not in the allowlist")
    setprop(nodes, order, "/chosen", "dram-size", u64(DRAM_SIZE), "48 GiB, as this Mac has")
    setprop(nodes, order, "/chosen", "board-id", u32(0x5A), "placeholder")
    setprop(nodes, order, "/chosen", "dram-vendor-id", u32(0x5B), "placeholder")
    for nub, uuid in SYNTH_UUID.items():
        path = "/arm-io/" + nub
        if path in nodes:
            setprop(nodes, order, path, "uuid", uuid.encode() + b"\0",
                    "dropped by the collector; placeholder")

    # disp0's clock ids index /arm-io clock-frequencies from 256; 712 MHz is T6030's fixed clk_disp0
    freqs = [0] * 256
    for i, cid in enumerate(struct.unpack("<2I", getprop(nodes, "/arm-io/disp0", "clock-ids"))):
        freqs[cid - 256] = 712000000 if i == 0 else 0
    setprop(nodes, order, "/arm-io", "clock-frequencies", struct.pack("<256I", *freqs),
            "not in the allowlist; placeholder rates")
    setprop(nodes, order, "/arm-io/mcc", "name", b"mcc\0", "not in the allowlist")
    setprop(nodes, order, "/arm-io/mcc", "reg",
            u64(0x2_8000_0000 - 0x2_0000_0000) + u64(0x200000) +
            u64(0x2_8040_0000 - 0x2_0000_0000) + u64(0x200000),
            "not in the allowlist; placeholder windows")

    seg = getprop(nodes, "/arm-io/dcp/iop-dcp-nub", "segment-ranges")
    cmap = "/chosen/carveout-memory-map"
    setprop(nodes, order, cmap, "name", b"carveout-memory-map\0", "not in the allowlist")
    for i in range(len(seg) // 32):
        phys, iova, remap, size, flags = struct.unpack_from("<QQQII", seg, 32 * i)
        rid = SYNTH_REGION_IDS[i] if i < len(SYNTH_REGION_IDS) else 200 + i
        if flags == 0xA or rid is None:
            continue
        setprop(nodes, order, cmap, "region-id-%d" % rid,
                u64(phys) + u64((size + 0x3FFF) & ~0x3FFF),
                "dcp segment %d as one carveout, T6030's region number" % i)
        if i == 6:
            setprop(nodes, order, "/vram", "name", b"vram\0", "not in the allowlist")
            setprop(nodes, order, "/vram", "reg", u64(phys) + u64(size),
                    "dcp segment 6, which holds the boot framebuffer")


def build(nodes, order):
    children = {p: [] for p in order}
    for p in order:
        if p == "/":
            continue
        parent = p.rsplit("/", 1)[0] or "/"
        if parent not in children:
            raise SystemExit("%s has no parent node %s in the allowlist" % (p, parent))
        children[parent].append(p)

    def node(path):
        props = list(nodes[path])
        if path != "/" and not any(n == "name" for n, _ in props):
            props.append(("name", path.rsplit("/", 1)[1].encode() + b"\0"))
        out = struct.pack("<II", len(props), len(children[path]))
        for name, data in props:
            if len(name) >= 32:
                raise SystemExit("property name %s too long" % name)
            out += name.encode().ljust(32, b"\0") + struct.pack("<I", len(data))
            out += data + b"\0" * (-len(data) % 4)
        for child in children[path]:
            out += node(child)
        return out

    return node("/")


def synthetic_t6031_nodes():
    """Build a self-contained synthetic J516C/T6031 ADT matching real hardware layout."""
    u32 = lambda *vals: struct.pack("<%dI" % len(vals), *vals)
    u64 = lambda *vals: struct.pack("<%dQ" % len(vals), *vals)
    cstr = lambda s: s.encode("ascii") + b"\0"
    seg_pack = lambda phys, iova, remap, size, unk: struct.pack(
        "<QQQII", phys, iova, remap, size, unk
    )

    ARM_IO_BASE = 0x2_0000_0000
    reg_rel = lambda addr, size: u64(addr - ARM_IO_BASE, size)

    # PMGR device entry (48 bytes, struct pmgr_device in src/pmgr.c)
    def pmgr_dev(dev_id, name, psreg_idx, offset_bytes, parent0=0, parent1=0, flags=0):
        # flags(B), unk1(H), id1(B), parent0(H), parent1(H), unk3(2B), addr_offset(B),
        # psreg_idx(B), unk4(4B), group_and_offset(I), unk5(6B), id2(H), unk6(4B), name(16s)
        addr_offset = (offset_bytes >> 3) & 0xFF
        group_and_offset = (psreg_idx << 24) | (offset_bytes & 0xFFFFFF)
        return struct.pack(
            "<BHBHH2sBB4sI6sH4s16s",
            flags,
            0,
            dev_id & 0xFF,
            parent0,
            parent1,
            b"\0\0",
            addr_offset,
            psreg_idx,
            b"\0\0\0\0",
            group_and_offset,
            b"\0" * 6,
            dev_id,
            b"\0\0\0\0",
            name.encode("ascii").ljust(16, b"\0"),
        )

    # PMGR reg windows (index 0: 0x292280000, index 1: 0x292800000, index 2: 0x408e80000)
    pmgr_regs = (
        reg_rel(0x2_9228_0000, 0x10000)
        + reg_rel(0x2_9280_0000, 0x10000)
        + reg_rel(0x4_08E8_0000, 0x10000)
    )
    # ps-regs: 3 u32s per entry (reg_idx, reg_offset, mask/size)
    pmgr_ps_regs = (
        u32(0, 0x0, 0x10000)  # idx 0 -> 0x292280000
        + u32(1, 0x0, 0x10000)  # idx 1 -> 0x292800000
        + u32(2, 0x0, 0x10000)  # idx 2 -> 0x408e80000
    )
    pmgr_devs = b"".join([
        pmgr_dev(1, "GPX", 2, 0x000, 0),
        pmgr_dev(2, "AFR", 2, 0x100, 0),
        pmgr_dev(3, "GFX", 2, 0x110, 2),
        pmgr_dev(10, "DISP_SYS", 0, 0x200, 0),
        pmgr_dev(11, "DISP_CPU", 0, 0x2A0, 10),
        pmgr_dev(12, "DISP_FE", 0, 0x298, 11),
        pmgr_dev(20, "DISPEXT0_FE", 1, 0x4A0, 0),
        pmgr_dev(21, "DISPEXT1_FE", 1, 0x4F0, 0),
        pmgr_dev(22, "DISPEXT2_FE", 1, 0x500, 0),
        pmgr_dev(23, "DISPEXT3_FE", 1, 0x480, 0),
    ])

    # SGX perf-states: 14 pstates (0=off, 1..13 active) x 4 voltage tables (14 * 8 * 4 bytes)
    perf_states = b""
    sram_states = b""
    for tbl in range(4):
        for p in range(14):
            hz = 0 if p == 0 else (338_000_000 + (p - 1) * 80_000_000)
            mv = 0 if p == 0 else (580 + (p - 1) * 25 + tbl * 5)
            perf_states += u32(hz, mv)
            sram_states += u32(hz, 0 if p == 0 else max(mv, 815))

    # CS and AFR aux perf states: 16-byte header (1 die, 7 states) + 7 * (u64 uv, u64 hz)
    aux_states = u64(1, 7)
    for k in range(7):
        aux_states += u64(620_000 + k * 30_000, 400_000_000 + k * 150_000_000)

    g15_power_prop_names = [
        "gpu-perf-base-pstate",
        "gpu-avg-power-filter-tc-ms",
        "gpu-avg-power-ki-only",
        "gpu-avg-power-kp",
        "gpu-avg-power-min-duty-cycle",
        "gpu-avg-power-target-filter-tc",
        "gpu-fast-die0-integral-gain",
        "gpu-fast-die0-proportional-gain",
        "gpu-perf-boost-ce-step",
        "gpu-perf-boost-min-util",
        "gpu-perf-filter-drop-threshold",
        "gpu-perf-filter-time-constant",
        "gpu-perf-filter-time-constant2",
        "gpu-perf-integral-gain",
        "gpu-perf-integral-gain2",
        "gpu-perf-integral-min-clamp",
        "gpu-perf-proportional-gain",
        "gpu-perf-proportional-gain2",
        "gpu-perf-tgt-utilization",
        "gpu-power-sample-period",
        "gpu-ppm-filter-time-constant-ms",
        "gpu-ppm-ki",
        "gpu-ppm-kp",
        "gpu-pwr-filter-time-constant",
        "gpu-pwr-integral-gain",
        "gpu-pwr-integral-min-clamp",
        "gpu-pwr-min-duty-cycle",
        "gpu-pwr-proportional-gain",
        "gpu-pwr-sample-period-aic-clks",
        "gpu-se-engagement-criteria",
        "gpu-se-filter-time-constant",
        "gpu-se-filter-time-constant-1",
        "gpu-se-inactive-threshold",
        "gpu-se-ki",
        "gpu-se-ki-1",
        "gpu-se-kp",
        "gpu-se-kp-1",
        "gpu-se-reset-criteria",
        "gpu-se-tgt",
    ]
    sgx_props = [
        ("name", cstr("sgx")),
        ("reg", reg_rel(0x4_0800_0000, 0x100_0000)),
        ("clock-gates", u32(3)),  # GFX -> parent AFR (id 2)
        ("perf-state-count", u32(14)),
        ("gpu-num-perf-states", u32(13)),
        ("perf-state-table-count", u32(4)),
        ("perf-states", perf_states),
        ("perf-states-sram", sram_states),
        ("cs-perf-states", aux_states),
        ("afr-perf-states", aux_states),
        ("gpu-fast-die0-sensor-mask", u32(0x8080)),
        ("gpu-idleoff-standby-timer", u32(100)),
        ("gpu-region-base", u64(0x10B_E000_0000)),
        ("gpu-region-size", u64(0x10_0000)),
        ("gfx-shared-region-base", u64(0x10B_E100_0000)),
        ("gfx-shared-region-size", u64(0x40_0000)),
        ("gfx-shared-l2-region-base", u64(0x10B_E200_0000)),
        ("gfx-shared-l2-region-size", u64(0x10_0000)),
        ("gfx-handoff-base", u64(0x10B_E300_0000)),
        ("gfx-handoff-size", u64(0x4_0000)),
    ]
    for idx, pname in enumerate(g15_power_prop_names):
        val = 1 if pname == "gpu-perf-base-pstate" else (100 + idx)
        sgx_props.append((pname, u32(val)))

    # Shared DCP firmware text segment (aliased by dcp and dcpext0..3)
    DCP_TEXT_PHYS = 0x100_0010_0000
    DCP_TEXT_SIZE = 0x4_0000
    DCP_TEXT_REMAP = 0x100_0000_0000
    DART_VM_BASE = 0x100_0000_0000
    DART_VM_SIZE = 0x10_0000_0000

    # Panel DCP segments (8 segments matching t6031_host.c SID0_SEGS/SID4_SEGS)
    dcp_segs = b"".join([
        seg_pack(DCP_TEXT_PHYS, DCP_TEXT_REMAP, DCP_TEXT_REMAP, DCP_TEXT_SIZE, 1),          # 0: __TEXT
        seg_pack(0x100_0020_0000, 0x100_0010_0000, 0x100_0010_0000, 0x4_0000, 0),           # 1: __DATA
        seg_pack(0x100_0028_0000, 0x100_0028_0000, 0x100_0028_0000, 0x2_0000, 0xA),         # 2: __OS_LOG
        seg_pack(0x100_0030_0000, 0x100_0020_0000, 0x100_0020_0000, 0x4_0000, 2),           # 3: __HEAP
        seg_pack(0x100_0038_0000, 0x100_0030_0000, 0x100_0030_0000, 0x2_0000, 2),           # 4: disp0 SID0
        seg_pack(0x100_003C_0000, 0x100_0040_0000, 0x100_0040_0000, 0x2_0000, 2),           # 5: piodma SID4
        seg_pack(0x10B_D148_4000, 0x100_0050_0000, 0x100_0050_0000, 0x10_0000, 2),          # 6: framebuffer
        seg_pack(0x100_0040_0000, 0x100_0070_0000, 0x100_0070_0000, 0x2_0000, 2),           # 7: extra
    ])

    nodes = {}
    order = []

    def add(path, props):
        nodes[path] = list(props)
        order.append(path)

    add("/", [
        ("name", cstr("device-tree")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
        ("compatible", b"J516cAP\0AppleARM\0"),
    ])
    add("/arm-io", [
        ("name", cstr("arm-io")),
        ("#address-cells", u32(2)),
        ("#size-cells", u32(2)),
        ("ranges", u64(0, ARM_IO_BASE, 0x10_0000_0000)),
    ])
    add("/arm-io/pmgr", [
        ("name", cstr("pmgr")),
        ("reg", pmgr_regs),
        ("ps-regs", pmgr_ps_regs),
        ("devices", pmgr_devs),
    ])
    add("/arm-io/sgx", sgx_props)
    add("/arm-io/gfx-asc", [
        ("name", cstr("gfx-asc")),
        ("reg", reg_rel(0x4_0A40_0000, 0x6_C000)),
        ("segment-names", cstr("__TEXT;__DATA")),
        (
            "segment-ranges",
            seg_pack(0x100_0100_0000, 0x1100_0000, 0x100_0100_0000, 0x8_0000, 1)
            + seg_pack(0x100_0110_0000, 0x1200_0000, 0x100_0110_0000, 0x4_0000, 0),
        ),
    ])
    add("/arm-io/gfx-asc/iop-gfx-nub0", [
        ("name", cstr("iop-gfx-nub0")),
    ])
    add("/arm-io/disp0", [
        ("name", cstr("disp0")),
        ("clock-ids", u32(256, 257)),
    ])
    add("/arm-io/dcp", [
        ("name", cstr("dcp")),
        ("reg", reg_rel(0x3_86C0_0000, 0x4000) + reg_rel(0x3_8685_0000, 0x4000)),
        ("clock-gates", u32(12, 11)),
    ])
    add("/arm-io/dcp/iop-dcp-nub", [
        ("name", cstr("iop-dcp-nub")),
        ("pre-loaded", u32(1)),
        ("running", u32(1)),
        ("segment-ranges", dcp_segs),
        ("segment-names", cstr("__TEXT;__DATA;__OS_LOG;__HEAP;disp0;piodma;framebuffer;extra")),
    ])
    add("/arm-io/dart-dcp", [
        ("name", cstr("dart-dcp")),
        ("compatible", cstr("dart,t8110")),
        ("reg", reg_rel(0x3_8530_C000, 0x4000)),
        ("vm-base", u64(DART_VM_BASE)),
        ("vm-size", u64(DART_VM_SIZE)),
        ("pt-region-5", u64(0x100_0050_0000, 0x100_0054_0000)),
    ])
    add("/arm-io/dart-disp0", [
        ("name", cstr("dart-disp0")),
        ("compatible", cstr("dart,t8110")),
        ("reg", reg_rel(0x3_8530_4000, 0x4000) + reg_rel(0x3_8530_0000, 0x4000)),
        ("vm-base", u64(DART_VM_BASE)),
        ("vm-size", u64(DART_VM_SIZE)),
        ("pt-region-0", u64(0x100_0054_0000, 0x100_0058_0000)),
        ("pt-region-4", u64(0x100_0058_0000, 0x100_005C_0000)),
    ])

    # Four external display processors dcpext0..3 (matching WAVE1-SYNTHESIS.md Section 1.1)
    dcpext_specs = [
        (0, 0x3_06C0_0000, 0x3_0530_C000, 0x3_0530_4000, 1047, 20),
        (1, 0x4_4AC0_0000, 0x4_4930_C000, 0x4_4930_4000, 1083, 21),
        (2, 0x4_4EC0_0000, 0x4_4D30_C000, 0x4_4D30_4000, 1119, 22),
        (3, 0x2_CAC0_0000, 0x2_C930_C000, 0x2_C930_4000, 1155, 23),
    ]
    for n, cp, fw_dart, disp_dart, irq, clk_gate in dcpext_specs:
        sl = 0x100_0060_0000 + n * 0x10_0000
        ext_segs = b"".join([
            seg_pack(DCP_TEXT_PHYS, DCP_TEXT_REMAP, DCP_TEXT_REMAP, DCP_TEXT_SIZE, 1),     # __TEXT (shared)
            seg_pack(sl + 0x0_0000, 0x100_0010_0000, 0x100_0010_0000, 0x2_0000, 0),        # __DATA
            seg_pack(sl + 0x2_0000, sl + 0x2_0000, sl + 0x2_0000, 0x2_0000, 0xA),          # __OS_LOG
            seg_pack(sl + 0x4_0000, 0x100_0020_0000, 0x100_0020_0000, 0x2_0000, 2),        # __HEAP
        ])
        add(f"/arm-io/dcpext{n}", [
            ("name", cstr(f"dcpext{n}")),
            ("reg", reg_rel(cp, 0x4000)),
            ("clock-gates", u32(clk_gate)),
        ])
        add(f"/arm-io/dcpext{n}/iop-dcpext{n}-nub", [
            ("name", cstr(f"iop-dcpext{n}-nub")),
            ("pre-loaded", u32(1)),
            ("segment-ranges", ext_segs),
            ("segment-names", cstr("__TEXT;__DATA;__OS_LOG;__HEAP")),
        ])
        add(f"/arm-io/dart-dcpext{n}", [
            ("name", cstr(f"dart-dcpext{n}")),
            ("compatible", cstr("dart,t8110")),
            ("reg", reg_rel(fw_dart, 0x4000)),
            ("vm-base", u64(DART_VM_BASE)),
            ("vm-size", u64(DART_VM_SIZE)),
        ])
        add(f"/arm-io/dart-dispext{n}", [
            ("name", cstr(f"dart-dispext{n}")),
            ("compatible", cstr("dart,t8110")),
            ("reg", reg_rel(disp_dart, 0x4000) + reg_rel(disp_dart - 0x4000, 0x4000)),
            ("interrupts", u32(irq)),
            ("vm-base", u64(DART_VM_BASE)),
            ("vm-size", u64(DART_VM_SIZE)),
            ("pt-region-0", u64(sl + 0x8_0000, sl + 0x8_8000)),
            ("pt-region-4", u64(sl + 0x8_8000, sl + 0x9_0000)),
        ])

    add("/arm-io/pmp", [
        ("name", cstr("pmp")),
        ("interrupts", u32(1181, 1180, 1183, 1182)),
    ])
    add("/arm-io/pmp/iop-pmp-nub", [
        ("name", cstr("iop-pmp-nub")),
        ("dram-capacity", u32(48)),
    ])
    add("/arm-io/dart-pmp", [
        ("name", cstr("dart-pmp")),
        ("reg", reg_rel(0x2_9030_0000, 0x4000)),
    ])
    return nodes, order


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    if sys.argv[1] == "--synthetic":
        nodes, order = synthetic_t6031_nodes()
    else:
        nodes, order = parse(sys.argv[1])
    if "/" not in nodes:
        raise SystemExit("no root node")
    synthesize(nodes, order)
    blob = build(nodes, order)
    with open(sys.argv[2], "wb") as f:
        f.write(blob)
    print("ADT: %d nodes, %d bytes" % (len(order), len(blob)))


if __name__ == "__main__":
    main()
