"""The one `claude -p` call shared by the benchmark scripts."""
import json, subprocess, tempfile

MODEL = "claude-opus-4-7"

def ask(prompt, timeout):
    """Return the CLI's JSON result; raise if the call failed.

    --safe-mode drops installed skills, plugins, MCP servers and CLAUDE.md, and
    --tools "" drops file access: otherwise the no-skill baseline could see the skills.
    --setting-sources "" drops personal settings. The empty working directory keeps this
    repo's git status out of the prompt.
    """
    # "--" because --tools takes a list and could swallow the prompt.
    with tempfile.TemporaryDirectory() as cwd:
        r = subprocess.run(["claude", "-p", "--safe-mode", "--tools", "", "--setting-sources", "",
                            "--output-format", "json", "--model", MODEL, "--", prompt],
                           capture_output=True, text=True, timeout=timeout, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError(f"claude exited {r.returncode}: {(r.stderr or r.stdout)[:300]}")
    d = json.loads(r.stdout)
    if d.get("is_error") or not d.get("result"):
        raise RuntimeError(f"claude returned no answer: {r.stdout[:300]}")
    return d
