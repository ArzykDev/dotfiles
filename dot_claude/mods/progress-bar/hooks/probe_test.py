"""Run probe.py against real processes: python3 probe_test.py (Linux, about 3 s)."""
import json
import os
import subprocess
import sys
import tempfile
import time

PROBE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe.py")

# Name: (bash script, expected number of commands, check on the first one)
CASES = {
    "loop": ("for i in 1 2 3 4; do echo [$i/4]; sleep 1; done > loop.log 2>&1", 1,
             lambda c: "[2/4]" in c["tails"][0]),
    "group": ("exec 3< big; { echo 40%; sleep 4; } < /dev/null > group.log 2>&1; true", 1,
              lambda c: "40%" in "".join(c["tails"])),
    "binary": ("{ head -c 5000 big; sleep 4; } | cat > data.bin", 1,
               lambda c: not any("\ufffd" in t for t in c["tails"])),
    "tee": ("exec > >(tee -a tee.log) 2>&1; echo 5%; sleep 4", 1, lambda c: "5%" in c["tails"][0]),
    "orphan": ("(sleep 4 &); sleep 4", 1, lambda c: True),
    "read": ("python3 -c \"import time; f = open('big', 'rb'); f.read(10 << 20); time.sleep(4)\"; true", 1,
             lambda c: c["read"]["name"] == "big" and 45 < c["read"]["percent"] < 55),
    "leftover": ("rm ses/tasks/leftover.output; sleep 4", 0, None),
    "accent": ("./převod-souborů.sh; true", 1, lambda c: True),
}

with tempfile.TemporaryDirectory(dir=sys.argv[1] if len(sys.argv) > 1 else None) as tmp:
    os.makedirs(f"{tmp}/ses/tasks")
    with open(f"{tmp}/big", "wb") as f:
        f.write(os.urandom(1 << 20) * 20)
    with open(f"{tmp}/převod-souborů.sh", "w") as f:
        f.write("#!/bin/bash\nsleep 4\n")
    os.chmod(f"{tmp}/převod-souborů.sh", 0o755)
    children = []
    hidden = dict(os.environ, __CLAUDE_CC_COMMAND_TEXT="eval 'pgrep -f x' && pwd -P")
    cases = {name: ["bash", "-c", script] for name, (script, _, _) in CASES.items()}
    cases["pgrep"] = ["bash", "-c", 'eval "unset -v __CLAUDE_CC_COMMAND_TEXT"; sleep 4; true']
    for name, argv in cases.items():
        with open(f"{tmp}/ses/tasks/{name}.output", "w") as out:
            children.append(subprocess.Popen(argv, cwd=tmp, stdout=out, stderr=out, env=hidden, start_new_session=True))
    time.sleep(1.5)
    try:
        # The session id is the folder before /tasks/, made unique by the temporary folder's name.
        found = json.loads(subprocess.check_output([sys.executable, PROBE, f"{os.path.basename(tmp)}/ses"]))
        by_id = {}
        for command in found:
            by_id.setdefault(command["id"].split(".")[0], []).append(command)
        for name, (_, count, check) in CASES.items():
            got = by_id.get(name, [])
            assert len(got) == count, (name, got)
            assert not check or check(got[0]), (name, got)
        assert "pgrep -f x" in by_id["pgrep"][0]["command"], by_id["pgrep"]
    finally:
        for child in children:
            try:
                os.killpg(child.pid, 15)
            except ProcessLookupError:
                pass
            child.wait()
print("ok")
