#!/usr/bin/env python3
"""How to run this game here? Prints reports, Proton builds, current options and wiki facts.

launchinfo.py NAME|APPID    launchinfo.py --selftest
"""
import datetime as dt, io, json, re, sys, tarfile, urllib.parse
from collections import Counter
from pathlib import Path

import machine
from game_check import CACHE, cached, get, section, start
from machine import STEAM, dig, load

DUMPS = "https://api.github.com/repos/bdefore/protondb-data/contents/reports"
PCGW = "https://www.pcgamingwiki.com/w/api.php?format=json&"
VIDEO = ("hdr", "upscaling", "framegen", "ray tracing", "60 fps", "120 fps", "ultrawidescreen",
         "vsync", "borderless windowed", "direct3d versions", "vulkan versions", "opengl versions", "anticheat")
DLLS = {"nvngx_dlss.dll": "DLSS", "nvngx_dlssg.dll": "DLSS frame gen", "libxess.dll": "XeSS",
        "amd_fidelityfx_dx12.dll": "FSR 3.1+ DX12 (PROTON_FSR4_UPGRADE candidate)",
        "amd_fidelityfx_vk.dll": "FSR 3.1+ Vulkan", "amd_fidelityfx_loader_dx12.dll": "FSR 4 SDK loader",
        "amd_fidelityfx_upscaler_dx12.dll": "FSR 4 SDK upscaler",
        "d3d12core.dll": "DX12 Agility SDK", "unityplayer.dll": "Unity",
        "easyanticheat_eos_setup.exe": "Easy Anti-Cheat", "easyanticheat_setup.exe": "Easy Anti-Cheat",
        "beservice.exe": "BattlEye", "beservice_x64.exe": "BattlEye",
        "discord-rpc.dll": "Discord Rich Presence", "discord_game_sdk.dll": "Discord Rich Presence",
        "discord_partner_sdk.dll": "Discord Rich Presence", "discordrpc.dll": "Discord Rich Presence"}


def setup(appid):
    """How Steam runs the game now -> its launch options"""
    tools = dig(load(STEAM / "config/config.vdf"), "InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping")
    print("forced compat tool:", dig(tools, appid, "name") or "none (Steam's default)", "| global:", dig(tools, "0", "name") or "none")
    current = ""
    for f in STEAM.glob("userdata/*/config/localconfig.vdf"):
        if opts := dig(load(f), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps", appid, "LaunchOptions"):
            current += f" {opts}"
            print("current launch options:", opts)
    games = machine.installed()
    if appid not in games:
        print("not installed")
        return current
    path = games[appid][1]
    found = {DLLS[p.name.lower()] for p in path.rglob("*") if p.name.lower() in DLLS}
    info = path.parent.parent / f"compatdata/{appid}/config_info"
    used = re.search(r"/(?:common|compatibilitytools\.d)/([^/\n]+)/", info.read_text()) if info.exists() else None
    print("Proton last used:", used[1] if used else "unknown / native")
    if "Easy Anti-Cheat" in found:
        print("Proton EasyAntiCheat Runtime installed:", "1826330" in games)
    print("installed at:", path, "| files show:", ", ".join(sorted(found)) or "nothing notable")
    return current


def dump_date(name):
    m = re.match(r"reports_([a-z]{3})[a-z]*(\d+)_(\d{4})", name)
    try:
        return dt.datetime.strptime(" ".join(m.groups()), "%b %d %Y").date().isoformat() if m else ""
    except ValueError:
        return ""


def pick_reports(dump, appid):
    """The 60 newest reports for one game. Cuts the 500 MB of JSON at the record ends instead of parsing it."""
    wanted = re.compile(rb'"appId": "?%s\b' % appid.encode())
    found, seen, rest = [], 0, b""
    while data := dump.read(1 << 22):
        *records, rest = (rest + data).split(b"\n  },\n")
        seen += len(records)
        if not seen:
            raise ValueError("the ProtonDB dump has a new format")
        found += filter(wanted.search, records)
    found += filter(wanted.search, [rest.rpartition(b"\n  }")[0]])
    found = [json.loads(r.lstrip(b"[\n") + b"}") for r in found]
    return sorted(found, key=lambda r: -r["timestamp"])[:60]


def reports(appid):
    newest = max(json.loads(cached("protondb-dumps.json", DUMPS, 7).read_bytes()), key=lambda f: dump_date(f["name"]))
    dump = cached(newest["name"], newest["download_url"], 1000)
    for old in CACHE.glob("reports_*"):
        if old != dump:
            old.unlink()
    print("dump of", dump_date(dump.name))
    with tarfile.open(dump) as tar:
        return pick_reports(tar.extractfile(next(m for m in tar if m.name.endswith(".json"))), appid)


def show_report(r):
    a, s = r["responses"], r.get("systemInfo", {})
    tool = a.get("customProtonVersion") or a.get("protonVersion") or a.get("variant", "?")
    print(f"\n[{dt.date.fromtimestamp(r['timestamp'])}] works={a.get('verdict')} oob={a.get('verdictOob', '-')} "
          f"tool={tool} | {s.get('gpu', '?')[:45]} | {s.get('gpuDriver', '?')[:25]} | {s.get('xWindowManager', '?')}")
    if a.get("launchOptions"):
        print("  opts:", a["launchOptions"][:400])
    faults = [k for k, v in a.items() if v == "yes" and (k.endswith("Faults") or k == "significantBugs")]
    if faults:
        print("  faults:", ", ".join(faults))
    for k, v in {**(a.get("notes") or {}), "concluding": a.get("concludingNotes")}.items():
        if v:
            print(f"  {k}: {' '.join(str(v).split())[:500]}")


def proton_tools():
    dirs = {p.parent for d in (STEAM, Path("/usr/share/steam")) for p in d.glob("compatibilitytools.d/*/proton")}
    dirs |= {p.parent for lib in machine.libraries() for p in lib.glob("steamapps/common/Proton*/proton")}
    return sorted(dirs, key=lambda p: p.name)


def proton_vars(tool):
    """PROTON_* names the build really reads: its Python code and its steam.exe helper."""
    files = [tool / "proton", *tool.glob("*.py"), *(tool / "protonfixes").glob("*.py"), *tool.glob("files/lib/wine/*/steam.exe")]
    blob = b"\n".join(f.read_bytes() for f in files if f.is_file())
    return {m.decode() for m in re.findall(rb"PROTON_[A-Z0-9_]+", blob + b"\n" + blob.replace(b"\0", b""))}


def builds(appid, options):
    tools = {t: proton_vars(t) for t in proton_tools()}
    if not tools:
        return print("no Proton build installed")
    for t in tools:
        print(f"{t.name}: {(t / 'version').read_text().strip() if (t / 'version').exists() else '?'}")
    print("variable -> builds that read it (NONE = dead flag here)")
    asked = {"PROTON_ENABLE_WAYLAND", "PROTON_FSR4_UPGRADE", "PROTON_FORCE_HDR", "PROTON_DISCORD_BRIDGE"}
    for v in sorted(asked | set(re.findall(r"PROTON_[A-Z0-9_]+", options))):
        print(f"  {v}: {', '.join(t.name for t, known in tools.items() if v in known) or 'NONE'}")
    for t in tools:
        fix = t / f"protonfixes/gamefixes-steam/{appid}.py"
        if fix.exists():
            print(f"\nper-game fix shipped in {t.name}:\n{fix.read_text()}")


def wiki(appid, name):
    def parse(title):
        q = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "wikitext", "redirects": 1})
        return json.loads(get(PCGW + q)).get("parse")

    def owns(p):
        return p and re.search(rf"steam appid[^\n]*\b{appid}\b", p["wikitext"]["*"])

    page = parse(re.sub(r"[™®©]", "", name).strip())
    if not owns(page):
        q = urllib.parse.urlencode({"action": "query", "list": "search", "srlimit": 3, "srsearch": re.sub(r"[™®©]", "", name)})
        titles = [x["title"] for x in json.loads(get(PCGW + q))["query"]["search"]]
        page = next((p for p in map(parse, titles) if owns(p)), None)
    if not page:
        return print("no PCGamingWiki page with this app ID")
    print("https://www.pcgamingwiki.com/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")))
    text = page["wikitext"]["*"]
    fields = dict(re.findall(r"^\|\s*([^=\n]+?)\s*=[ \t]*(.*)$", text, re.M))
    for k in VIDEO:
        v = " | ".join(filter(None, (fields.get(k), fields.get(k + " tech"), fields.get(k + " notes"))))
        if v:
            print(f"{k}: {v[:400]}")
    for line in text.splitlines():
        if re.search(r"\b(proton|wine|linux|steam deck|command line)\b", line, re.I) and not line.startswith("|"):
            print("  >", line.strip()[:300])


def selftest():
    assert dump_date("reports_nov1_2026.tar.gz") > dump_date("reports_oct1_2026.tar.gz") > dump_date("reports_dec12_2025.tar.gz")
    assert dump_date("README.md") == ""
    rows = [{"app": {"steam": {"appId": i}}, "timestamp": n} for n, i in enumerate(("70", "7", 70, "70"))]
    dump = json.dumps(rows, indent=2).encode()
    assert [r["timestamp"] for r in pick_reports(io.BytesIO(dump), "70")] == [3, 2, 0]
    try:
        pick_reports(io.BytesIO(json.dumps(rows).encode()), "70")
        raise SystemExit("a new dump format must not look like zero reports")
    except ValueError:
        print("ok")


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        sys.exit(__doc__)
    if sys.argv[1] == "--selftest":
        return selftest()
    appid, name = start(" ".join(sys.argv[1:]))
    if not appid:
        sys.exit("No app ID, so nothing more to look up.")
    current = section("On this machine", lambda: setup(appid)) or ""
    found = section("ProtonDB reports", lambda: reports(appid)) or []
    options = [r["responses"].get("launchOptions") or "" for r in found]
    common = Counter(t for o in options for t in set(o.split()) if t.lower() != "%command%")
    print(f"options across {len(found)} newest reports:", ", ".join(f"{t} x{n}" for t, n in common.most_common(20)) or "none")
    gpu = machine.gpus()[0][0]
    same_vendor = re.compile(r"AMD|Radeon|RADV" if "AMD" in gpu else r"NVIDIA" if "NVIDIA" in gpu else r"Intel.*(Arc|Graphics)", re.I)
    # sorted() is stable, so each group stays newest first
    for r in sorted(found, key=lambda r: not same_vendor.search(r.get("systemInfo", {}).get("gpu", "")))[:20]:
        show_report(r)
    section("Proton builds", lambda: builds(appid, " ".join([current, *options])))
    if name:
        section("PCGamingWiki", lambda: wiki(appid, name))


if __name__ == "__main__":
    main()
