#!/usr/bin/env python3
"""What matters for games on this Linux machine. Read-only.

machine.py    machine.py --selftest
"""
import ctypes, fcntl, json, os, re, shutil, struct, subprocess, sys
from pathlib import Path

FLATPAK = Path.home() / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
NATIVE = Path.home() / ".local/share/Steam"
DEBIAN = Path.home() / ".steam/debian-installation"
STEAM = next((p for p in (NATIVE, DEBIAN, FLATPAK) if (p / "config").exists()), NATIVE)


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def session():
    """Agent and SSH shells lack the desktop's variables, the user's systemd has them."""
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    for line in run("systemctl", "--user", "show-environment").splitlines():
        key, _, value = line.partition("=")
        if key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE"):
            os.environ[key] = value


def vdf(text):
    """Parse Valve KeyValues text into nested dicts."""
    root = {}
    stack, key = [root], None
    for s, brace in re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text):
        if brace == "{":
            child = stack[-1].setdefault(key, {})
            stack.append(child)
            key = None
        elif brace == "}":
            stack.pop()
        elif key is None:
            key = s
        else:
            stack[-1][key] = re.sub(r"\\(.)", r"\1", s)
            key = None
    return root


def load(path):
    return vdf(path.read_text(errors="replace")) if path.exists() else {}


def dig(d, *keys):
    # Steam is inconsistent about key case ("Valve"/"valve", "apps"/"Apps").
    for k in keys:
        d = next((v for n, v in d.items() if n.lower() == k.lower()), {}) if isinstance(d, dict) else {}
    return d


def libraries():
    return [Path(lib["path"]) for lib in dig(load(STEAM / "steamapps/libraryfolders.vdf"), "libraryfolders").values()]


def installed():
    """-> {appid: (name, folder)}"""
    games = {}
    for lib in libraries():
        for f in lib.glob("steamapps/appmanifest_*.acf"):
            a = dig(load(f), "AppState")
            if "appid" in a:
                games[a["appid"]] = (a.get("name", "?"), f.parent / "common" / a.get("installdir", "?"))
    return games


def intel_eus():
    """Execution units: the 80 and 96 EU Iris Xe share one name but not one speed."""
    for node in sorted(Path("/dev/dri").glob("renderD*")):
        value = ctypes.c_int(0)
        try:
            with open(node, "rb+", buffering=0) as f:
                # DRM_IOCTL_I915_GETPARAM with I915_PARAM_EU_TOTAL. Other drivers reject it.
                fcntl.ioctl(f, 0xC0106446, struct.pack("=iiQ", 34, 0, ctypes.addressof(value)))
        except OSError:
            continue
        if value.value:
            return value.value


def from_vulkan(text):
    devs = [dict(re.findall(r"(\w+)\s*=\s*(.*)", b)) for b in re.split(r"^GPU\d+:", text, flags=re.M)[1:]]
    kinds = {"PHYSICAL_DEVICE_TYPE_DISCRETE_GPU": "discrete", "PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU": "integrated"}
    return [(d["deviceName"], kinds[d["deviceType"]], d.get("driverInfo", "")) for d in devs if d.get("deviceType") in kinds]


def from_glx(text):
    m = re.search(r"Device: (.*)", text)
    if not m or "llvmpipe" in m[1]:
        return []
    version = re.search(r"Version: (.*)", text)
    kind = "integrated" if "Unified memory: yes" in text else "discrete"
    return [(m[1], kind, f"Mesa {version[1]}" if version else "")]


def from_lspci(text):
    found = []
    for chip in re.findall(r"(?:VGA|3D|Display)[^:]*: (.*?)(?: \(rev \w+\))?$", text, re.M):
        chip = chip.replace("Advanced Micro Devices, Inc. [AMD/ATI]", "AMD")
        vendor, model = chip.split()[0], re.findall(r"\[([^\]]+)\]", chip)
        name = f"{vendor} {model[-1].replace('Mobile', 'Laptop')}" if model else chip
        found.append((name, "discrete" if vendor == "NVIDIA" else "type unknown", ""))
    return found


def gpus():
    """-> [(name, kind, driver)], discrete first"""
    found = from_vulkan(run("vulkaninfo", "--summary"))
    if not found:
        found = from_glx(run("glxinfo", "-B"))
        # glxinfo knows only the default card, so a hybrid laptop's second one comes from lspci,
        # whose names can be as vague as "RX 7900 XT/7900 XTX/7900 GRE".
        found += [g for g in from_lspci(run("lspci")) if not found or g[0].split()[0] not in found[0][0]]
    found = sorted(found, key=lambda g: g[1]) or [("unknown", "type unknown", "")]
    if "Intel" in found[0][0] and (eus := intel_eus()):
        found[0] = (f"{found[0][0]} {eus}EUs", *found[0][1:])
    return found


def from_kscreen(text):
    for o in json.loads(text)["outputs"]:
        if o.get("enabled"):
            mode = next((m["name"] for m in o["modes"] if m["id"] == o["currentModeId"]), "?")
            hdr = {True: "on", False: "off, supported"}.get(o.get("hdr"), "no")
            vrr = {0: "never", 1: "always", 2: "automatic"}.get(o.get("vrrPolicy"), "no")
            yield f"{o['name']} {mode} | scale {o['scale']:.2f} | HDR {hdr} | VRR {vrr}"


def from_gdctl(text):
    monitors, _, logical = text.partition("Logical monitors:")
    scales = {}
    for block in logical.split("Logical monitor #")[1:]:
        scale = re.search(r"Scale: ([\d.]+)", block)
        for name in re.findall(r"──(\S+) \(", block.split("Monitors:")[-1]):
            scales[name] = float(scale[1])
    for block in re.split(r"──Monitor ", monitors)[1:]:
        name = block.split()[0]
        mode = re.search(r"(\d+x\d+@[\d.]+)", block)
        if name in scales and mode:
            hdr = "on" if re.search(r"color-mode ⇒\s+bt2100", block) else "off, supported" if "bt2100" in block else "no"
            vrr = "on" if re.search(r"refresh-rate-mode ⇒\s+variable", block) else \
                "off, supported" if "min-refresh-rate" in block else "no"
            yield f"{name} {mode[1]} | scale {scales[name]:.2f} | HDR {hdr} | VRR {vrr}"


def displays():
    desktop, found = os.environ.get("XDG_CURRENT_DESKTOP", ""), []
    try:
        if "KDE" in desktop:  # never without a session: kscreen-doctor dumps core then
            found = list(from_kscreen(run("kscreen-doctor", "-j")))
        elif "GNOME" in desktop:
            found = list(from_gdctl(run("gdctl", "show", "-p")))
    except (ValueError, KeyError):
        pass
    for f in () if found else sorted(Path("/sys/class/drm").glob("card*-*/modes")):
        if modes := f.read_text().split():
            found.append(f"{f.parent.name} {modes[0]} (largest mode; current one, scale, HDR and VRR unknown)")
    return found or ["none found"]


def discord():
    """Can games reach Discord? Flatpak Steam links the Flatpak Discord's socket into its sandbox itself."""
    def live(pattern):
        return any(p.exists() for p in Path(os.environ["XDG_RUNTIME_DIR"]).glob(pattern))
    native, flatpak = live("discord-ipc-*"), live("app/com.discordapp.Discord/discord-ipc-*")
    if flatpak if STEAM == FLATPAK else native:
        return "reachable"
    if native:
        return "running, but Flatpak Steam can't see a native Discord"
    if flatpak:
        return "running as a Flatpak, native Steam needs its socket symlinked to $XDG_RUNTIME_DIR/discord-ipc-0"
    return "not found, probably not running"


def report():
    cpu = re.search(r"model name\s*:\s*(.*)", Path("/proc/cpuinfo").read_text())
    mem = dict(re.findall(r"(\w+):\s+(\d+) kB", Path("/proc/meminfo").read_text()))
    vram = [int(f.read_text()) / 2**30 for f in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")]
    battery = [f.read_text().strip() for f in Path("/sys/class/power_supply").glob("BAT*/status")]
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)', Path("/etc/os-release").read_text(), re.M))
    desktop = [os.environ[k] for k in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE") if k in os.environ]
    print("host:", os.uname().nodename, "|", osr.get("PRETTY_NAME", "?"), "|", " ".join(desktop) or "no desktop session")
    print("cpu:", cpu[1] if cpu else "?", f"({os.cpu_count()} threads)")
    for gpu in gpus():
        print("gpu:", " | ".join(filter(None, gpu)))
    if vram:
        print("vram:", ", ".join(f"{v:.0f} GiB" for v in vram))
    print(f"ram: {int(mem['MemTotal']) / 2**20:.1f} GiB, {int(mem['MemAvailable']) / 2**20:.1f} GiB free now"
          f" | disk: {shutil.disk_usage(Path.home()).free / 2**30:.0f} GiB free in home")
    for d in displays():
        print("display:", d)
    print("power:", "no battery" if not battery else "on battery" if "Discharging" in battery else "laptop, plugged in",
          "|", run("tuned-adm", "active") or run("powerprofilesctl", "get") or "profile unknown")
    print("steam:", "Flatpak" if STEAM == FLATPAK else "native" if STEAM.exists() else "not installed")
    print("on PATH:", ", ".join(filter(shutil.which, ("gamescope", "gamemoderun", "mangohud", "protontricks", "heroic", "lutris"))) or "no gaming tools")
    if apps := {a for a in run("flatpak", "list", "--columns=application").splitlines()
                if re.search(r"heroicgames|lutris|bottles|ProtonPlus|protontricks|MangoHud|gamescope|Proton-GE", a, re.I)}:
        print("Flatpaks:", ", ".join(sorted(apps)))
    if STEAM == FLATPAK and "MANGOHUD=1" in run("flatpak", "override", "--user", "--show", "com.valvesoftware.Steam"):
        print("MangoHud: already on for every game")
    print("discord:", discord())


def selftest():
    t = vdf('"A" { "1" { "LaunchOptions" "X=\\"a,b\\" %command%" } "name" "n" }')
    assert dig(t, "a", "1", "launchoptions") == 'X="a,b" %command%' and t["A"]["name"] == "n"
    assert dig(t, "a", "2", "launchoptions") == {}
    vk = ("GPU0:\n\tdeviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n\tdeviceName = Intel(R) UHD\n"
          "GPU1:\n\tdeviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU\n\tdeviceName = NVIDIA GeForce RTX 4070 Laptop GPU\n\tdriverInfo = 580\n"
          "GPU2:\n\tdeviceType = PHYSICAL_DEVICE_TYPE_CPU\n\tdeviceName = llvmpipe\n")
    assert from_vulkan(vk) == [("Intel(R) UHD", "integrated", ""), ("NVIDIA GeForce RTX 4070 Laptop GPU", "discrete", "580")]
    assert from_glx("    Device: llvmpipe (LLVM)") == [] == from_glx("")
    assert from_glx("  Device: Mesa Iris (0x1)\n  Version: 26.3\n  Unified memory: yes") == [("Mesa Iris (0x1)", "integrated", "Mesa 26.3")]
    pci = from_lspci("00:02.0 VGA compatible controller: Intel Corporation Alder Lake-P GT2 [Iris Xe Graphics] (rev 0c)\n"
                     "01:00.0 3D controller: NVIDIA Corporation AD106M [GeForce RTX 4070 Max-Q / Mobile] (rev a1)\n"
                     "c4:00.0 Display controller: Advanced Micro Devices, Inc. [AMD/ATI] Phoenix1 (rev c4)\n"
                     "03:00.0 VGA compatible controller: ASPEED Technology, Inc. ASPEED Graphics Family")
    assert [g[0] for g in pci] == ["Intel Iris Xe Graphics", "NVIDIA GeForce RTX 4070 Max-Q / Laptop",
                                   "AMD Phoenix1", "ASPEED Technology, Inc. ASPEED Graphics Family"]
    ks = {"outputs": [{"name": "DP-1", "enabled": True, "currentModeId": "1", "modes": [{"id": "1", "name": "2560x1440@144"}],
                       "scale": 1.25, "hdr": False, "vrrPolicy": 2}, {"name": "HDMI", "enabled": False}]}
    assert list(from_kscreen(json.dumps(ks))) == ["DP-1 2560x1440@144 | scale 1.25 | HDR off, supported | VRR automatic"]
    gd = ('Monitors:\n├──Monitor eDP-1 (A)\n│ └──1920x1200@60.0\n└──Monitor DP-1 (B)\n  └──2560x1440@144.0\n   ├──min-refresh-rate ⇒  48\n'
          '   ├──color-mode ⇒  bt2100\n   ├──supported-color-modes ⇒  [default, bt2100]\n\nLogical monitors:\n├──Logical monitor #1\n│  ├──Scale: 1.25\n'
          '│  └──Monitors: (1)\n│      └──DP-1 (B)\n└──Logical monitor #2\n   ├──Scale: 1.333\n   └──Monitors: (1)\n       └──eDP-1 (A)\n')
    assert list(from_gdctl(gd)) == ["eDP-1 1920x1200@60.0 | scale 1.33 | HDR no | VRR no",
                                    "DP-1 2560x1440@144.0 | scale 1.25 | HDR on | VRR off, supported"]
    print("ok")


session()
if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else report()
