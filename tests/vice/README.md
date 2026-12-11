# Emulator tests

`test_docs.py` runs C64 code in a headless [VICE](https://vice-emu.sourceforge.io/)
and checks what the machine does. Most tests take their code straight from the
`SKILL.md` files, so an edit that breaks an example fails here. Run it after changing
an example. It takes about a minute, and it covers only the examples listed in the
script, not every snippet in the skills.

```sh
sudo apt install vice 64tass xvfb
python3 tests/vice/test_docs.py                      # everything
python3 tests/vice/test_docs.py kernal_file_write    # one test
```

## ROMs

The C64 and 1541 ROMs are copyrighted and not included, and Debian and Ubuntu package
VICE without them. Point `VICE_ROMS` at a folder that holds these files; without it,
VICE uses the ROMs of its own installation.

| File | SHA-1 |
|------|-------|
| `kernal-901227-03.bin` | `1d503e56df85a62fee696e7618dc5b4e781df1bb` |
| `basic-901226-01.bin` | `79015323128650c742a3694c9429aa91f355905e` |
| `chargen-901225-01.bin` | `adc7c31e18c7c7413d54802ef2f4193da14711aa` |
| `dos1541-325302-01+901229-05.bin` | `ab16f56989b27d89babe5f89c5a8cb3da71a82f0` |

The 1541 file is the two 8 KB chips joined: `325302-01` first, then `901229-05`.

```sh
VICE_ROMS=~/c64-roms python3 tests/vice/test_docs.py
```
