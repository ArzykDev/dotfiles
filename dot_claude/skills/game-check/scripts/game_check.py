#!/usr/bin/env python3
"""Will this game run here? Prints the machine, Steam, ProtonDB, anti-cheat and FPS facts.

game_check.py NAME|APPID     look up one game
game_check.py --list [FPS]   benchmarked games averaging >= FPS (default 30)
              --gpu NAME     use another card's benchmarks, named as on Notebookcheck
game_check.py --selftest
"""
import html, http.client, json, re, sys, tarfile, time, urllib.parse, urllib.request
from pathlib import Path

import machine

CACHE = Path.home() / ".cache/game-check"
INDEX = "https://www.notebookcheck.net/Mobile-Graphics-Cards-Benchmark-List.844.0.html?deskornote=2"
AC_URL = "https://raw.githubusercontent.com/AreWeAntiCheatYet/AreWeAntiCheatYet/master/games.json"
DECK = {0: "Unknown", 1: "Unsupported", 2: "Playable", 3: "Verified"}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.read()
    except http.client.HTTPException as e:  # a cut connection, the only failure that is no OSError
        raise OSError(repr(e)) from e


def cached(name, url, days):
    """-> path of the downloaded file"""
    f = CACHE / name
    if f.exists() and time.time() - f.stat().st_mtime < days * 86400:
        return f
    try:
        data = get(url)
    except OSError as e:
        if f.exists():
            print(f"  (stale cache for {name}: {e})")
            return f
        raise
    CACHE.mkdir(parents=True, exist_ok=True)
    part = f.with_name(name + ".part")
    part.write_bytes(data)
    return part.replace(f)


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", re.sub("['’´`]", "", html.unescape(s).lower())).strip()


def matches(query, name):
    """Whole-word containment either way, so "Portal" does not match "Portalarium"."""
    q, n = f" {norm(query)} ", f" {norm(name)} "
    return bool(q.strip() and n.strip()) and (q in n or n in q)


def strip(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def parse_bench(page):
    """-> [(game, year, [(setting, [(fps, laptop+cpu)])])]"""
    games = []
    for block in re.split(r'<div class="gpugame_surrounding"', page)[1:]:
        head = re.search(r'<h3 class="gpugame_header">(.*?)</h3>(.*?)</div>', block, re.S)
        if not head:
            continue
        rows = []
        for part in re.split(r'<div class="gpugame_details"\s*>', block)[1:]:
            setting = strip(part.split("</div>", 1)[0])
            runs = []
            for chunk in part.split('class="gpugame_resulta"')[1:]:
                # Only the chunk head: what follows can be hundreds of kB of SVG.
                m = re.match(r'[^>]*>\s*([\d.]+)[^<]*</a>.*?<b>\[X\]</b></a>(.*?)(?:<br><br>|</div>)', chunk[:3000], re.S)
                if m:
                    runs.append((float(m[1]), strip(m[2])))
            if runs:
                rows.append((setting, runs))
        if rows:
            games.append((strip(head[1]), strip(head[2]), rows))
    return games


def avg(runs):
    return sum(f for f, _ in runs) / len(runs)


def words(s):
    return set(norm(re.sub(r"\(.*?\)", " ", s)).split())


def pick_page(gpu, index):
    """Longest index name fully contained in the GPU's name -> [(name, url)], several if tied."""
    have = words(gpu)
    model = {w for w in have if re.search(r"\d", w)}  # "7900", "80eus": without these it's another card
    # The index says "Iris Xe Graphics G7 80EUs", drivers never say G7.
    fits = [(len(w), n, u) for n, u in index.items() if (w := words(n) - {"g7"}) and model <= w <= have]
    return [(n, u) for size, n, u in fits if size == max(fits)[0]]


def bench_index():
    page = cached("gpu-index.html", INDEX, 90).read_text(errors="replace")
    links = re.findall(r'<a[^>]+href="?(https://[^" >]+\.\d+\.0\.html)"?[^>]*>(.*?)</a>', page, re.S)
    return {strip(n): u for u, n in links}


def bench(gpu):
    index = bench_index()
    pages = [(gpu, index[gpu])] if gpu in index else pick_page(gpu, index)
    if len(pages) != 1:
        raise ValueError(f"no single benchmark page for \"{gpu}\" ({', '.join(n for n, _ in pages) or 'no match'}); "
                         f"search {CACHE}/gpu-index.html for the card and pass its name with --gpu")
    label, url = pages[0]
    print(f"  benchmarks of: {label}, on Windows ({url})")
    games = parse_bench(cached(f"bench-{norm(label).replace(' ', '-')}.html", url, 90).read_text(errors="replace"))
    if not games:
        raise ValueError("no games parsed; Notebookcheck markup probably changed")
    return games


def section(title, fn):
    """Returns what fn returns. One dead source must not hide the others."""
    print(f"\n## {title}")
    try:
        return fn()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError) as e:
        code = getattr(e, "code", None)
        print("  no entry (404)" if code == 404 else f"  LOOKUP FAILED: {type(e).__name__}: {e}")


def resolve(query):
    """-> (appid or None, name). An exact installed name wins: the store search misses delisted games."""
    games = machine.installed()
    if query.isdigit():
        print(f"Picked: app ID {query}")
        return query, games.get(query, [None])[0]
    for appid, (name, _) in games.items():
        if norm(name) == norm(query):
            print(f"Picked: {name} ({appid}), installed")
            return appid, name
    url = "https://store.steampowered.com/api/storesearch/?cc=us&l=english&term=" + urllib.parse.quote(query)
    items = json.loads(get(url)).get("items", [])
    if not items:
        print("  not on Steam")
        return None, query
    hit = next((i for i in items if norm(i["name"]) == norm(query)), items[0])
    others = [f"{i['name']} ({i['id']})" for i in items if i is not hit][:5]
    print(f"Picked: {hit['name']} ({hit['id']}). Other hits: {', '.join(others) or 'none'}")
    return str(hit["id"]), hit["name"]


def steam(appid):
    """-> the game's name"""
    d = json.loads(get(f"https://store.steampowered.com/api/appdetails?appids={appid}&l=english"))[appid]
    if not d["success"]:
        raise ValueError("Steam returned no data for this appid (delisted or region-locked?)")
    d = d["data"]
    print(f"  {d['name']} | {d['release_date']['date']} | native Linux: {d['platforms']['linux']}")
    if d.get("drm_notice"):
        print("  DRM:", strip(d["drm_notice"]))
    for key in ("pc_requirements", "linux_requirements"):
        for level, text in d[key].items() if isinstance(d.get(key), dict) else ():
            if text := strip(text).split(":", 1)[-1].strip():
                print(f"  {key} {level}: {text}")
    return d["name"]


def protondb(appid):
    d = json.loads(get(f"https://www.protondb.com/api/v1/reports/summaries/{appid}.json"))
    print(f"  tier {d['tier']} | trending {d['trendingTier']} | {d['total']} reports | confidence {d['confidence']}")
    print(f"  reports: https://www.protondb.com/app/{appid}")


def deck(appid):
    d = json.loads(get("https://store.steampowered.com/saleaction/ajaxgetdeckappcompatibilityreport"
                       f"?nAppID={appid}&l=english"))["results"]
    if not d:
        return print("  no entry")
    print("  Steam Deck:", DECK.get(d["resolved_category"], d["resolved_category"]))
    for i in d["resolved_items"]:
        print("   -", i["loc_token"].split("_TestResult_")[-1])


def anticheat(appid, name):
    hits = [g for g in json.loads(cached("anticheat.json", AC_URL, 3).read_text())
            if (appid and str(g["storeIds"].get("steam")) == appid) or (name and norm(g["name"]) == norm(name))]
    if not hits:
        print("  not listed: UNKNOWN for online games (the list has gaps), check recent reports")
    for g in hits:
        print(f"  {g['name']}: {g['status']} | {', '.join(g['anticheats'])}")
        for n in g["notes"]:
            print("   -", n[0])


def fps(name, gpu):
    hits = [g for g in bench(gpu) if matches(name, g[0])]
    if not hits:
        print("  not benchmarked on this GPU; estimate from a similar game or search for videos")
    for game, year, rows in hits:
        print(f"  {game} ({year})")
        for setting, runs in rows:
            detail = "; ".join(f"{f:g} {info}" for f, info in runs[:4])
            print(f"   {setting}: avg {avg(runs):.0f} fps, n={len(runs)}  [{detail}]")


def list_games(minimum, gpu):
    print(f"Best standard setting averaging >= {minimum:g} fps, newest first:")
    blocked = {norm(g["name"]): g["status"] for g in json.loads(cached("anticheat.json", AC_URL, 3).read_text())
               if g["status"] in ("Broken", "Denied")}
    for game, year, rows in bench(gpu):
        ok = [(s, r) for s, r in rows if avg(r) >= minimum and re.match(r"(low|med\.|high|ultra|QHD|4K) \d", s)]
        if ok:
            s, r = ok[-1]
            print(f"  {game} ({year}): {s} = {avg(r):.0f} fps, n={len(r)}"
                  + (f"  ! anti-cheat on Linux: {blocked[norm(game)]}" if norm(game) in blocked else ""))


def selftest():
    run_ = ('<a href="#x" class="gpugame_resulta" title="t">{}</a> <div><a onclick="y"><b>[X]</b></a> '
            '<span>Lap</span><br>Some CPU{}</div>')
    page = ('<div class="gpugame_surrounding" id="a"><h3 class="gpugame_header"><a>Foo&amp;Bar</a></h3> <span>2022</span> </div>'
            '<div class="gpugame_details" ><abbr><b>low</b> 1280x720</abbr></div>' + run_.format("40", "") + run_.format("60.5", "<br><br>min: 1")
            + '<div class="gpugame_details"  >Extra Preset 1920x1080</div>' + run_.format("20 (!)", ""))
    assert parse_bench(page) == [("Foo&Bar", "2022", [
        ("low 1280x720", [(40.0, "Lap Some CPU"), (60.5, "Lap Some CPU")]),
        ("Extra Preset 1920x1080", [(20.0, "Lap Some CPU")])])]
    assert matches("The Witcher 3: Wild Hunt", "The Witcher 3")
    assert matches("Baldur's Gate 3", "Baldur´s Gate 3")
    index = dict.fromkeys(("Intel Iris Xe Graphics G7 80EUs", "Intel Iris Xe Graphics G7 96EUs", "AMD Radeon RX 7900 XT", "AMD Radeon RX 7900 XTX",
                           "AMD Radeon RX 7900 GRE", "NVIDIA GeForce RTX 4070", "NVIDIA GeForce RTX 4070 Laptop", "AMD Radeon 780M"), "u")
    pick = lambda gpu: [n for n, _ in pick_page(gpu, index)]
    assert pick("Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2) (0x9a49) 96EUs") == ["Intel Iris Xe Graphics G7 96EUs"]
    assert pick("AMD Radeon RX 7900 XT (RADV NAVI31)") == ["AMD Radeon RX 7900 XT"]
    assert pick("NVIDIA GeForce RTX 4070 Laptop GPU") == ["NVIDIA GeForce RTX 4070 Laptop"]
    assert len(pick("AMD Radeon RX 7900 XT/7900 XTX/7900 GRE")) == 3  # tie: the caller must ask
    assert pick("AMD Radeon RX 7950 XT") == pick("Intel Iris Xe Graphics") == pick("unknown") == []
    assert not matches("Portal", "Portalarium") and not matches("™", "Foo")
    print("ok")


def start(query):
    """The part both lookups share -> (appid or None, name or None)"""
    section("Machine", machine.report)
    appid, name = section("Game", lambda: resolve(query)) or ((query, None) if query.isdigit() else (None, query))
    if appid:
        name = section("Steam", lambda: steam(appid)) or name
        section("ProtonDB", lambda: protondb(appid))
    return appid, name


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if args[0] == "--selftest":
        return selftest()
    gpu = None
    if "--gpu" in args:
        i = args.index("--gpu")
        gpu = args[i + 1] if len(args) > i + 1 else sys.exit("--gpu needs a name")
        del args[i:i + 2]
    gpu = gpu or machine.gpus()[0][0]
    if args and args[0] == "--list":
        try:
            return list_games(float(args[1]) if len(args) > 1 else 30, gpu)
        except (OSError, ValueError) as e:
            sys.exit(f"LOOKUP FAILED: {e}")
    if not args:
        sys.exit(__doc__)
    appid, name = start(" ".join(args))
    if appid:
        section("Valve compatibility", lambda: deck(appid))
    section("Anti-cheat on Linux", lambda: anticheat(appid, name))
    if name:
        section("Benchmarks (Notebookcheck)", lambda: fps(name, gpu))


if __name__ == "__main__":
    main()
