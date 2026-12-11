"""Drive a headless VICE C64 (x64sc) through its remote monitor."""
import atexit, os, re, shutil, signal, socket, subprocess, tempfile, time
from pathlib import Path

PAL_HZ, NTSC_HZ = 985248, 1022730
TMP = Path(tempfile.mkdtemp(prefix="c64-vice-"))
atexit.register(shutil.rmtree, TMP, ignore_errors=True)

# Without VICE_ROMS, VICE uses the ROMs of its own installation.
ROMS = {"-kernal": "kernal-901227-03.bin", "-basic": "basic-901226-01.bin",
        "-chargen": "chargen-901225-01.bin", "-dos1541": "dos1541-325302-01+901229-05.bin"}

def rom_args():
    folder = os.environ.get("VICE_ROMS")
    if not folder:
        return []
    paths = {opt: Path(folder).resolve() / name for opt, name in ROMS.items()}
    missing = [p.name for p in paths.values() if not p.is_file()]
    if missing:
        raise SystemExit(f"VICE_ROMS={folder} lacks: {', '.join(missing)}")
    return [str(x) for pair in paths.items() for x in pair]

class C64:
    """One emulated machine. Durations are emulated seconds; it runs in warp mode."""

    def __init__(self, *args, ntsc=False, boot=True):
        self.hz = NTSC_HZ if ntsc else PAL_HZ
        env = dict(os.environ, HOME=str(TMP), GDK_BACKEND="x11")
        for var in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
            env[var] = str(TMP / var)
            (TMP / var / "vice").mkdir(parents=True, exist_ok=True)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        log = TMP / "vice.log"
        with log.open("w") as out:
            self.proc = subprocess.Popen(
                ["xvfb-run", "-a", "x64sc", "-default", *rom_args(), "-warp", "+sound",
                 "-ntsc" if ntsc else "-pal", "-remotemonitor",
                 "-remotemonitoraddress", f"ip4://127.0.0.1:{port}", *map(str, args)],
                stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        self.sock = None
        atexit.register(self.close)
        for _ in range(100):
            try:
                self.sock = socket.create_connection(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("VICE did not start:\n" + log.read_text(errors="replace")[-1500:])
        self.sock.settimeout(60)
        self.running = True
        self.run(4)
        if boot and "READY." not in self.screen():
            raise RuntimeError("no READY prompt, are the ROMs installed?\n"
                               + log.read_text(errors="replace")[-1500:])

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        if self.proc.poll() is not None:
            return
        try:
            # Not SIGTERM: VICE then exits without flushing its printer file.
            self.sock.sendall(b"quit\n")
            self.proc.wait(15)
        except (AttributeError, OSError, subprocess.TimeoutExpired):
            os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait()

    def _read_until(self, pattern):
        data = b""
        while not re.search(pattern, data):
            chunk = self.sock.recv(65536)
            if not chunk:
                raise RuntimeError("VICE closed the monitor connection")
            data += chunk
        return data.decode("latin1")

    def _resume(self):
        self.sock.sendall(b"x\n")
        self.running = True

    def cmd(self, command):
        """Run a monitor command, which pauses the machine, and return its output."""
        if self.running:
            # Breaking in prints an extra prompt, so sync on a full register dump.
            self.sock.sendall(b"r\n")
            self._read_until(rb"\n\.;.*\n\(C:\$[0-9a-f]{4}\) $")
            self.running = False
        self.sock.sendall(command.encode() + b"\n")
        return self._read_until(rb"\(C:\$[0-9a-f]{4}\) $")

    def cycles(self):
        return int(re.search(r"\n\.;.* (\d+)\n", self.cmd("r"))[1])

    def run(self, seconds):
        end = self.cycles() + seconds * self.hz
        deadline = time.monotonic() + 120
        while self.cycles() < end:
            if time.monotonic() > deadline:
                raise RuntimeError("emulation is stuck")
            self._resume()
            time.sleep(0.05)

    def run_to(self, address):
        self.cmd(f"break exec {address:04x}")
        self._resume()
        self._read_until(rb"\(C:\$%04x\) $" % address)
        self.running = False
        self.cmd("delete")

    def mem(self, address, count):
        out = self.cmd(f"m {address:04x} {address + count - 1:04x}")
        data = [int(b, 16) for line in out.splitlines() if line.startswith(">C:")
                for b in line[9:59].split()]
        return data[:count]

    def put(self, address, data):
        for i in range(0, len(data), 16):
            self.cmd(f"> {address + i:04x} " + " ".join(f"{b:02x}" for b in data[i:i + 16]))

    def type(self, *lines, secs=2):
        """Type BASIC lines. Lowercase ASCII arrives as unshifted PETSCII."""
        for line in lines:
            assert len(line) <= 78, f"too long for the screen editor: {line}"
            self.cmd("keybuf " + line.lower() + "\\x0d")
            self.run(secs)

    def screen(self):
        def char(code):
            code &= 127
            return chr(code + 64) if code < 32 else chr(code) if code < 64 else "~"
        text = "".join(map(char, self.mem(0x0400, 1000)))
        rows = (text[i:i + 40].rstrip() for i in range(0, 1000, 40))
        return "\n".join(r for r in rows if r)
