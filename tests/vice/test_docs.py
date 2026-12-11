#!/usr/bin/env python3
"""Run the C64 code from the SKILL.md files in VICE and check what it does.

Usage: test_docs.py [test name ...]     See README.md for what must be installed.
"""
import re, shutil, subprocess, sys, traceback
from pathlib import Path

from vice import C64, TMP

REPO = Path(__file__).resolve().parents[2]
TESTS = {}

def test(f):
    TESTS[f.__name__] = f

def eq(got, want, what):
    if got != want:
        raise AssertionError(f"{what}: got {got!r}, want {want!r}")

def has(text, part, what):
    if part not in text:
        raise AssertionError(f"{what}: {part!r} not in:\n{text}")

# --- the documented code ---

def find(file, pattern):
    """The groups of the only match of pattern in a doc file."""
    hits = re.findall(pattern, (REPO / file).read_text())
    if len(hits) != 1:
        raise AssertionError(f"{file}: {len(hits)} matches for {pattern!r}, want 1")
    return hits[0]

def block(file, marker):
    """The only fenced code block that contains marker."""
    blocks = re.findall(r"```\w*\n(.*?)```", (REPO / file).read_text(), re.S)
    hits = [b for b in blocks if marker in b]
    if len(hits) != 1:
        raise AssertionError(f"{file}: {len(hits)} code blocks with {marker!r}, want 1")
    return hits[0]

def basic(source):
    return [re.sub(r"\s*: REM.*", "", line) for line in source.strip().splitlines()]

def asm(source):
    """Assemble for $C000. Write names in lowercase: -a makes uppercase shifted PETSCII."""
    src, out = TMP / "a.s", TMP / "a.bin"
    src.write_text("*=$c000\n" + re.sub(r"#'(\w)(?!')", r"#'\1'", source) + "\n")
    subprocess.run(["64tass", "-q", "-b", "-a", "-o", out, src], check=True)
    return out.read_bytes()

# --- helpers for the machine ---

def alive(c):
    c.type('print"al"+"ive"')
    return "ALIVE" in c.screen()

def with_disk(name):
    disk = TMP / f"{name}.d64"
    subprocess.run(["c1541", "-format", f"{name},01", "d64", disk], check=True, capture_output=True)
    return disk

def drive(disk):
    return ["-drive8type", "1541", "-drive8truedrive", "-8", disk]

def clear(c):
    c.type("print chr$(147)")

# --- tests ---

@test
def cia_timer_irq():
    source = block("c64-cia/SKILL.md", "handler:")
    work = "; ... do periodic work ..."
    has(source, work, "timer example")
    source = source.replace(work, "inc $c100\n bne +\n inc $c101\n+")
    hi, lo = find("c64-cia/SKILL.md", r"use \$(\w\w)(\w\w) on NTSC")
    ntsc = re.sub(r"#\$\w\w(\s.*\n\s+STA \$DC04)", rf"#${lo}\1", source)
    ntsc = re.sub(r"#\$\w\w(\s*\n\s+STA \$DC05)", rf"#${hi}\1", ntsc)
    if ntsc == source:
        raise AssertionError("could not switch the example to NTSC")
    for is_ntsc, code in ((False, source), (True, ntsc)):
        with C64(ntsc=is_ntsc) as c:
            c.put(0xC000, asm(code))
            c.put(0xC100, [0, 0])
            c.type("sys49152")
            start, count = c.cycles(), int.from_bytes(bytes(c.mem(0xC100, 2)), "little")
            c.run(5)
            count = int.from_bytes(bytes(c.mem(0xC100, 2)), "little") - count
            rate = count * c.hz / (c.cycles() - start)
            if not 59 < rate < 61:
                raise AssertionError(f"{rate:.1f} IRQs/s with ntsc={is_ntsc}, want 60")
            eq(alive(c), True, "BASIC alive")

@test
def irq_handler_endings():
    """$EA81 must work for a $0314 handler; the bare RTI the docs warn about must not."""
    for ending, works in (("lda $dc0d\n jmp $ea81", True), ("rti", False)):
        with C64() as c:
            c.put(0xC000, asm(" sei\n lda #<h\n sta $314\n lda #>h\n sta $315\n cli\n rts\n"
                              f"h inc $c100\n {ending}"))
            c.type("sys49152")
            before = c.mem(0xC100, 1)
            c.run(1)
            eq(c.mem(0xC100, 1) != before, works, f"handler keeps firing with {ending!r}")

@test
def basic_rom_to_ram():
    with C64() as c:
        c.type(*basic(block("c64-memory-map/SKILL.md", "POKE 1, PEEK(1)")))
        c.type("run", secs=90)
        eq(c.mem(1, 1), [0x36], "$01")
        eq(alive(c), True, "BASIC alive")
        clear(c)
        c.type("poke41000,0:print peek(41000)")
        has(c.screen(), "\n 0\n", "RAM under BASIC is writable")

@test
def d018_pokes():
    doc = "c64-graphics/SKILL.md"
    char = find(doc, r"(POKE 53272,.*OR A)\s*: REM A picks CHAR base")
    screen = find(doc, r"(POKE 53272,.*OR A)\s*: REM A picks SCREEN base")
    with C64() as c:
        for a, poke, want in ((12, char, 0x1C), (32, screen, 0x24)):
            c.type("poke53272,21", f"a={a}", poke)
            eq(c.mem(0xD018, 1)[0] & 0xFE, want, poke)

@test
def kernal_file_write():
    doc = "c64-kernal/SKILL.md"
    name = find(doc, r'; OPEN 1,8,2,"(.*)"  then write').lower()
    code = asm(block(doc, "CHKOUT — make") + f'\nfname .text "{name}"\nfnamelen = *-fname\n')
    written = asm(" lda #'X")[1]
    with C64(*drive(with_disk("kernal"))) as c:
        c.put(0xC000, code)
        c.type("sys49152", secs=12)
        c.type("10 open15,8,15:input#15,a,b$:printa;b$", "run", secs=4)
        has(c.screen(), " 0 OK", "drive status")
        c.type("new", '10 open2,8,2,"filename,s,r"', "20 get#2,a$:print asc(a$)", "run", secs=8)
        has(c.screen(), f"\n {written}\n", "byte read back")

@test
def disk_commands():
    doc = "c64-disk/SKILL.md"
    with C64(*drive(with_disk("disk"))) as c:
        c.type(*basic(block(doc, '"NAME,S,W"')), "70 print a$", secs=1)
        clear(c)
        c.type("run", secs=25)
        has(c.screen(), "\nDATA\n", "SEQ write and read back")
        c.type("new", *basic(block(doc, "S0:OLDFILE")), secs=1)
        clear(c)
        c.type("run", secs=8)
        has(c.screen(), " 1 FILES SCRATCHED 0  0", "scratch of a missing file")
        c.type('save"oldfile",8', secs=15)
        clear(c)
        c.type("run", secs=10)
        has(c.screen(), " 1 FILES SCRATCHED 1  0", "scratch of one file")
        clear(c)
        c.type("open15,8,15:input#15,a", secs=3)
        has(c.screen(), "?ILLEGAL DIRECT", "INPUT# in direct mode")
        c.type("close15")
        clear(c)
        c.type('load"$",8 : list', secs=10)
        eq("BLOCKS FREE" in c.screen(), False, "LIST runs after a direct LOAD")
        c.type("list", secs=3)
        has(c.screen(), "BLOCKS FREE", "LIST as a separate entry")

@test
def list_to_printer():
    first, second = find("c64-io/SKILL.md", r"`(OPEN 4,4: CMD 4: LIST)`, then\s+as a \*\*separate\*\* "
                                            r"entry `(PRINT#4: CLOSE 4)`")
    paper = TMP / "printer.txt"
    with C64("-device4", "1", "-iecdevice4", "-virtualdev4", "-pr4drv", "ascii",
             "-pr4output", "text", "-pr4txtdev", "0", "-prtxtdev1", paper) as c:
        c.type("10 rem hello", first, second, secs=4)
        eq(c.mem(0x98, 1) + c.mem(0x9A, 1), [0, 3], "open files, output device")
        c.type('print"on"+"screen"')
        has(c.screen(), "ONSCREEN", "PRINT is back on the screen")
    has(paper.read_text(errors="replace"), "10 REM HELLO", "printout")

@test
def basic_stub():
    doc = "c64-disassembly/references/prg-and-vectors.md"
    rows = re.findall(r"^\$080\w: ((?:\w\w )+)", block(doc, "SYS token\n"), re.M)
    stub = bytes.fromhex("".join(rows))
    free = int(find(doc, r"\n\$(\w{4})\.\.\. +; first free byte"), 16)
    with C64() as c:
        c.type("10 sys 2064")
        eq(bytes(c.mem(0x0801, len(stub))), stub, "bytes of 10 SYS 2064")
        eq(int.from_bytes(bytes(c.mem(0x2D, 2)), "little"), free, "first free byte")
    # Code right at the documented address must survive LOAD, which relinks the lines.
    prg = TMP / "stub.prg"
    prg.write_bytes(b"\x01\x08" + stub.replace(b"2064", b"%d" % free)
                    + bytes([0xA9, 0x2A, 0x8D, 0x00, 0xC1, 0x60]))
    disk = with_disk("stub")
    subprocess.run(["c1541", disk, "-write", prg, "t"], check=True, capture_output=True)
    with C64(*drive(disk)) as c:
        c.put(0xC100, [0])
        c.type('load"t",8', secs=12)
        c.type("run")
        eq(c.mem(0xC100, 1), [0x2A], f"code at ${free:04X} ran")

@test
def registers_and_flags():
    with C64() as c:
        c.type("sys $c000")
        has(c.screen(), "?SYNTAX", "SYS with a hex number")
        clear(c)
        c.type("poke40960,85:print peek(40960)")
        has(c.screen(), "\n 148\n", "read under ROM returns ROM")
        # The clock runs, so the low byte only has a lower bound.
        c.put(0xA0, [1, 2, 3])
        c.type("sys65502")
        a, x, y = c.mem(780, 3)
        eq((a >= 3, x, y), (True, 2, 1), "RDTIM: A=low, X=mid, Y=high")
        c.type("poke780,9:poke781,8:poke782,7:sys65499")
        high, mid, low = c.mem(0xA0, 3)
        eq((high, mid, low >= 9), (7, 8, True), "SETTIM: A=low, X=mid, Y=high")
        c.put(0xC000, asm(" clv\n lda #$80\n cmp #1\n php\n pla\n sta $c100\n rts"))
        c.type("sys49152")
        eq(c.mem(0xC100, 1)[0] & 0x40, 0, "V after CMP with a signed overflow")

@test
def cartridge_romh():
    low, high = bytearray(8192), bytearray(8192)
    low[0x10:0x13] = b"\x4C\x10\x80"                # $8010: JMP $8010
    low[0x20:0x24], high[0x20:0x24] = b"LOW!", b"HIGH"
    high[0:2] = high[0x1FFC:0x1FFE] = b"\x10\x80"   # BASIC cold start / RESET vector
    cart = TMP / "cart.bin"
    cart.write_bytes(low + high)
    for option, romh in (("-cart16", 0xA000), ("-cartultimax", 0xE000)):
        with C64(option, cart, boot=False) as c:
            eq(bytes(c.mem(0x8020, 4)), b"LOW!", f"ROML with {option}")
            eq(bytes(c.mem(romh + 0x20, 4)), b"HIGH", f"ROMH with {option}")

@test
def ctrl_slows_list():
    """Pull the key's matrix row low through CIA1; the KERNAL then sees the key held."""
    jiffies = {}
    for key, row in (("none", 0), ("ctrl", 4), ("c=", 32)):
        with C64() as c:
            c.type(f'1 poke56321,0:poke56323,{row}:ti$="000000":list', secs=1)
            c.type(*(f"{i} rem" for i in range(10, 310, 10)), secs=0.3)
            c.cmd("keybuf run\\x0d")
            c.run_to(0xA474)                        # READY
            jiffies[key] = int.from_bytes(bytes(c.mem(0xA0, 3)), "big")
    if not (jiffies["ctrl"] > 5 * jiffies["none"] and jiffies["c="] < 2 * jiffies["none"]):
        raise AssertionError(f"LIST times in jiffies: {jiffies}")

def main():
    names = sys.argv[1:] or list(TESTS)
    if unknown := [n for n in names if n not in TESTS]:
        raise SystemExit(f"unknown tests: {unknown}\navailable: {', '.join(TESTS)}")
    if missing := [t for t in ("x64sc", "c1541", "64tass", "xvfb-run") if not shutil.which(t)]:
        raise SystemExit(f"not installed: {', '.join(missing)} (see README.md)")
    failed = 0
    for name in names:
        try:
            TESTS[name]()
            print(f"ok    {name}", flush=True)
        except Exception as e:
            failed += 1
            print(f"FAIL  {name}: {e}", flush=True)
            if not isinstance(e, AssertionError):
                traceback.print_exc()
    print(f"{len(names) - failed} of {len(names)} passed")
    raise SystemExit(bool(failed))

if __name__ == "__main__":
    main()
