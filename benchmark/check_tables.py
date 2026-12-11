#!/usr/bin/env python3
"""Check the opcode and SID note tables (OCR'd from a scanned book) for wrong numbers."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SIZE = {"imm": 2, "zp": 2, "zpx": 2, "zpy": 2, "abs": 3, "absx": 3, "absy": 3,
        "indx": 2, "indy": 2, "ind": 3, "acc": 1, "rel": 2, "imp": 1}
MODES = {"immediate": "imm", "zeropage": "zp", "zeropage,x": "zpx", "zeropage,y": "zpy",
         "absolute": "abs", "absolute,x": "absx", "absolute,y": "absy", "(indirect,x)": "indx",
         "(indirect),y": "indy", "indirect": "ind", "accumulator": "acc", "relative": "rel",
         "implied": "imp"}
# The documented NMOS 6502 set: mnemonic, then mode=opcode.
OPCODES = """
ADC imm=69 zp=65 zpx=75 abs=6D absx=7D absy=79 indx=61 indy=71
AND imm=29 zp=25 zpx=35 abs=2D absx=3D absy=39 indx=21 indy=31
ASL acc=0A zp=06 zpx=16 abs=0E absx=1E
BCC rel=90
BCS rel=B0
BEQ rel=F0
BIT zp=24 abs=2C
BMI rel=30
BNE rel=D0
BPL rel=10
BRK imp=00
BVC rel=50
BVS rel=70
CLC imp=18
CLD imp=D8
CLI imp=58
CLV imp=B8
CMP imm=C9 zp=C5 zpx=D5 abs=CD absx=DD absy=D9 indx=C1 indy=D1
CPX imm=E0 zp=E4 abs=EC
CPY imm=C0 zp=C4 abs=CC
DEC zp=C6 zpx=D6 abs=CE absx=DE
DEX imp=CA
DEY imp=88
EOR imm=49 zp=45 zpx=55 abs=4D absx=5D absy=59 indx=41 indy=51
INC zp=E6 zpx=F6 abs=EE absx=FE
INX imp=E8
INY imp=C8
JMP abs=4C ind=6C
JSR abs=20
LDA imm=A9 zp=A5 zpx=B5 abs=AD absx=BD absy=B9 indx=A1 indy=B1
LDX imm=A2 zp=A6 zpy=B6 abs=AE absy=BE
LDY imm=A0 zp=A4 zpx=B4 abs=AC absx=BC
LSR acc=4A zp=46 zpx=56 abs=4E absx=5E
NOP imp=EA
ORA imm=09 zp=05 zpx=15 abs=0D absx=1D absy=19 indx=01 indy=11
PHA imp=48
PHP imp=08
PLA imp=68
PLP imp=28
ROL acc=2A zp=26 zpx=36 abs=2E absx=3E
ROR acc=6A zp=66 zpx=76 abs=6E absx=7E
RTI imp=40
RTS imp=60
SBC imm=E9 zp=E5 zpx=F5 abs=ED absx=FD absy=F9 indx=E1 indy=F1
SEC imp=38
SED imp=F8
SEI imp=78
STA zp=85 zpx=95 abs=8D absx=9D absy=99 indx=81 indy=91
STX zp=86 zpy=96 abs=8E
STY zp=84 zpx=94 abs=8C
TAX imp=AA
TAY imp=A8
TSX imp=BA
TXA imp=8A
TXS imp=9A
TYA imp=98
"""

want = set()
for line in OPCODES.strip().splitlines():
    name, *forms = line.split()
    for form in forms:
        mode, code = form.split("=")
        want.add((name, mode, code, SIZE[mode]))

text = (REPO / "c64-assembly/references/instruction-set-6510.md").read_text()
rows = re.findall(r"^\s*\|\s*([^|]+?)\s*\|\s*([A-Z]{3})\b[^|]*\|\s*(\w\w)\s*\|\s*(\d)\s*\|", text, re.M)
got = [(n, MODES.get(re.sub(r"\s", "", m).lower(), m), c, int(b)) for m, n, c, b in rows]
errors = [f"opcode row not in the 6502 set: {r}" for r in got if r not in want]
errors += [f"opcode row missing: {r}" for r in sorted(want - set(got))]

text = (REPO / "c64-sid/references/music-note-values.md").read_text()
notes = re.findall(r"\|\s*(\d+)\s*\|\s*[A-G]#?-\d\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", text)
errors += [f"note {n}: {hi}*256+{lo} != {dec}" for n, dec, hi, lo in notes
           if int(hi) * 256 + int(lo) != int(dec)]
if len(notes) != 96:
    errors.append(f"expected 96 notes, found {len(notes)}")

print("\n".join(errors) or f"ok: {len(got)} opcode rows, {len(notes)} notes")
raise SystemExit(bool(errors))
