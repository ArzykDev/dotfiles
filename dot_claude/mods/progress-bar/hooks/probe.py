"""Print a session's running Bash tool commands as JSON: recent output and read position.

Usage: probe.py <session id>. Linux only (/proc).
"""
import json
import os
import stat
import sys

MIN_SIZE = 16 << 20


def link(pid, fd):
    try:
        return os.readlink(f"/proc/{pid}/fd/{fd}")
    except OSError:
        return ""


def task_output(pid, mark):
    # A redirect on a whole loop or group moves the shell's own stdout to fd 10 or up.
    for fd in (1, 10, 11, 12):
        path = link(pid, fd)
        # Deleted: the call has ended and only a leftover process still holds the file.
        if mark in path and not path.endswith(" (deleted)"):
            return path
    return ""


def main(session):
    mark = f"/{session}/tasks/"
    parent = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat", errors="replace") as f:
                parent[pid] = f.read().rpartition(")")[2].split()[1]
        except OSError:
            pass
    out = {pid: task_output(pid, mark) for pid in parent}
    roots = {}
    for pid in parent:
        if out[pid] and not out.get(parent[pid]):
            roots.setdefault(out[pid], pid)
    family = {pid: [pid] for pid in roots.values()}
    for pid in parent:
        up = parent[pid]
        while up in parent and up not in family:
            up = parent[up]
        if up in family and pid not in family:
            family[up].append(pid)

    commands = []
    for root, pids in family.items():
        logs, reads = {}, []
        for pid in pids:
            try:
                fds = os.listdir(f"/proc/{pid}/fd")
            except OSError:
                continue
            for fd in fds:
                path = f"/proc/{pid}/fd/{fd}"
                try:
                    st = os.stat(path)
                    if not stat.S_ISREG(st.st_mode):
                        continue
                    if fd in ("1", "2"):
                        logs[st.st_dev, st.st_ino] = (st.st_mtime, st.st_size, path)
                    elif st.st_size >= MIN_SIZE:
                        with open(f"/proc/{pid}/fdinfo/{fd}") as f:
                            info = dict(line.split(":", 1) for line in f if ":" in line)
                        pos = int(info["pos"])
                        if pos and int(info["flags"], 8) & os.O_ACCMODE == os.O_RDONLY:
                            reads.append((st.st_size, pos, os.path.basename(link(pid, fd))))
                except OSError:
                    continue
        tails = []
        for _, size, path in sorted(logs.values(), reverse=True):
            try:
                with open(path, "rb") as f:
                    f.seek(max(0, size - 4096))
                    data = f.read(4096)
                # A data file on stdout (`gzip -c x > x.gz`) is not a log.
                if b"\0" not in data:
                    tails.append(data.decode(errors="replace"))
            except OSError:
                pass
        try:
            with open(f"/proc/{root}/cmdline", "rb") as f:
                command = f.read()
            # Claude Code moves the text here when the command would match itself (`pgrep -f`).
            if b"__CLAUDE_CC_COMMAND_TEXT" in command:
                with open(f"/proc/{root}/environ", "rb") as f:
                    for entry in f.read().split(b"\0"):
                        if entry.startswith(b"__CLAUDE_CC_COMMAND_TEXT="):
                            command = entry
        except OSError:
            continue
        size, pos, name = max(reads, default=(0, 0, ""))
        commands.append({
            "id": os.path.basename(out[root]),
            "command": command.replace(b"\0", b" ").decode(errors="replace"),
            "tails": tails,
            "read": {"name": name, "percent": min(100, 100 * pos / size)} if size else None,
        })
    print(json.dumps(commands))


main(sys.argv[1])
