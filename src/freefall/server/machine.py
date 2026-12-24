"""What people ask about the PC itself: how hot and how busy the graphics card
is, how long it has been on, what is inside, what takes up the space, how much
memory one program takes, and the time in another city. Only looks: nothing
here changes anything, and nothing goes online."""

from __future__ import annotations

import asyncio
import ctypes
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..instant import InstantError

_I = re.I
_MY = r"(?:the |my |this |le |la |mon |ma |l')?"
_PC = rf"{_MY}(?:computer|pc|machine|laptop|ordinateur|ordi|windows)"
_CARD = rf"{_MY}(?:graphics? card|video card|gpu|carte graphique)"
_CPU = rf"{_MY}(?:cpu|processor|processeur)"
_WHO = r"(?P<who>[\w .'+-]{2,30}?)"
_ASKS = tuple((what, re.compile(said, _I)) for what, said in (
    ("heat", rf"(?:how (?:hot|warm) (?:is|does) (?:{_CARD}|{_CPU}|{_PC})(?: get| run)?|(?:is|does) (?:{_CARD}|{_CPU}|{_PC}) (?:too |very |over)?(?:hot|warm|heating|overheating|cool)(?: right now| enough)?|(?:what(?:'s| is) )?(?:the )?temperature (?:of )?(?:{_CARD}|{_CPU}|{_PC})|(?:what(?:'s| is) )?(?:{_CARD}|{_CPU}|{_PC})(?:'s)? temp(?:erature)?s?|(?:est[- ]ce que )?(?:{_CARD}|{_CPU}|{_PC}) (?:chauffe|est (?:trop )?chaude?)|(?:quelle est )?la temp[ée]rature (?:de |du )(?:{_CARD}|{_CPU}|{_PC}))"),
    ("card use", rf"how (?:busy|full|much (?:memory|vram) (?:is|does)) (?:is )?{_CARD}(?: us(?:e|ing))?|how much (?:vram|video memory|graphics memory) (?:is (?:used|free|left)|do i have(?: left)?|am i using)|(?:is )?{_CARD} (?:busy|full|usage)|how much {_CARD} (?:is (?:used|being used)|memory(?: is (?:used|free|left))?)"),
    ("uptime", rf"how long (?:has|have) (?:{_PC}) been (?:on|running|up|awake)|(?:when|since when) (?:did i (?:last )?(?:start|turn on|boot|restart)|was) {_PC}(?: last)?(?: started| restarted| turned on)?|uptime|depuis (?:quand|combien de temps) (?:est[- ]ce que )?{_PC} (?:est allum[ée]e?|tourne)"),
    ("card", rf"(?:what|which)(?:'s| is)? (?:kind of |type of |sort of )?{_CARD}(?: is (?:it|this|in (?:here|my pc|this pc|it)))?(?: do i have| have i got| am i using)?|(?:quelle (?:est ma |est la )?)carte graphique.*"),
    ("processor", rf"(?:what|which)(?:'s| is)? (?:kind of |type of |sort of )?{_CPU}(?: is (?:it|this|in (?:here|my pc|this pc|it)))?(?: do i have| have i got| am i using)?|quel (?:est mon |est le )?processeur.*"),
    ("version", r"(?:what|which)(?:'s| is)? (?:my |the )?(?:version of windows|windows version|windows)(?: (?:do i have|have i got|am i (?:on|using|running)|is (?:this|it|that|installed)))?|quelle (?:est ma |est la )?version de windows.*"),
    ("inside", rf"(?:what(?:'s| is| are) (?:inside |in )?|tell me |show me )(?:the )?(?:{_PC}(?:'s)?(?: specs?| made of)?|specs? (?:of|for) {_PC})|(?:what are )?my (?:pc )?specs|how (?:good|powerful|strong|fast) is {_PC}|(?:c'est quoi|quelles sont) (?:les caract[ée]ristiques (?:de |du )?|dans ){_PC}"),
    ("space", rf"what(?:'s| is| are|s)? (?:taking|using|eating|filling)(?: up)? (?:all )?(?:the |my |so much |up )?(?:(?:disk |storage |hard drive )?space|disk|drive|storage|ssd|{_PC})(?: (?:on|in) (?:the |my )?(?:pc|computer|disk|drive|ssd|c|d))?(?: drive)?|(?:why is|what fills) (?:the |my )?(?:disk|drive|ssd|storage)(?: so)?(?: full)?|(?:what|which) (?:are )?(?:the |my )?(?:biggest|largest|heaviest) (?:things|folders|games|programs|files and folders)(?: (?:are there|do i have|on (?:the |my )?(?:pc|computer|disk|drive)))?|qu'est[- ]ce qui prend (?:toute |autant de |de )?(?:la )?place.*"),
    ("free", r"(?:combien|quel(?:le)? espace) (?:de place |d'espace )?(?:il )?(?:me )?reste(?:[- ]t[- ]il)?(?: (?:de|d'|comme) ?(?:place|espace|stockage))?(?: (?:sur|dans) .{2,20})?|(?:how full|is) (?:is )?(?:the |my )?(?:disk|drive|ssd|storage)(?: full| almost full)?"),
    ("of one", rf"how much (?P<m>memory|ram|cpu|processor|power) (?:is|does) {_WHO} (?:using|us(?:e|ed by)|taking(?: up)?|take(?: up)?|eating|need)(?: right now| now)?|(?:is|why is) {_WHO.replace('who', 'who2')} (?:using|taking|eating) (?:so much|a lot of|too much|lots of|much) (?P<m2>memory|ram|cpu|processor|power)|combien de (?P<m3>m[ée]moire|ram|processeur) (?:utilise|prend|consomme) {_WHO.replace('who', 'who3')}"),
    ("time in", r"(?:what(?:'s| is)? (?:the )?(?:current )?time(?: is it)?(?: right now| now)? (?:in|at|over in) (?P<city>[\w .'-]{3,30}?)|what time (?:it is|is it) (?:in|at) (?P<city2>[\w .'-]{3,30}?)|(?:quelle heure (?:est[- ]il|il est)|il est quelle heure) (?:[àa]|au|en|aux) (?P<city3>[\w .'-]{3,30}?)|(?P<city4>[\w .'-]{3,30}?) time)(?: right now| now| maintenant| en ce moment)?"),
))  # fmt: skip

# The names Windows gives to the time of a place, and who lives by it.
_ZONES = {
    "Tokyo Standard Time": "tokyo|osaka|kyoto|japan|japon", "Korea Standard Time": "seoul|séoul|korea|south korea|corée|corée du sud", "China Standard Time": "beijing|pékin|pekin|shanghai|china|chine|hong kong|shenzhen", "Taipei Standard Time": "taipei|taiwan",
    "Singapore Standard Time": "singapore|singapour|malaysia|malaisie|kuala lumpur|philippines|manila|manille", "SE Asia Standard Time": "bangkok|thailand|thaïlande|vietnam|hanoi|hanoï|jakarta", "India Standard Time": "india|inde|delhi|new delhi|mumbai|bombay|bangalore",
    "Arabian Standard Time": "dubai|dubaï|abu dhabi|emirates|émirats", "Arab Standard Time": "saudi arabia|arabie saoudite|riyadh|riyad|kuwait|qatar|doha", "Israel Standard Time": "israel|israël|tel aviv|jerusalem|jérusalem", "Turkey Standard Time": "turkey|turquie|istanbul", "Russian Standard Time": "moscow|moscou|russia|russie",
    "Egypt Standard Time": "cairo|le caire|egypt|égypte", "Morocco Standard Time": "morocco|maroc|casablanca|rabat", "W. Central Africa Standard Time": "algeria|algérie|algiers|alger|tunisia|tunisie|tunis|nigeria|lagos|cameroon|cameroun", "South Africa Standard Time": "south africa|afrique du sud|johannesburg|cape town|le cap", "E. Africa Standard Time": "kenya|nairobi|ethiopia|éthiopie",
    "GMT Standard Time": "london|londres|england|angleterre|uk|the uk|united kingdom|ireland|irlande|dublin|scotland|écosse|portugal|lisbon|lisbonne", "Greenwich Standard Time": "iceland|islande|senegal|sénégal|dakar|ivory coast|côte d'ivoire|abidjan",
    "Romance Standard Time": "paris|france|brussels|bruxelles|belgium|belgique|madrid|spain|espagne|barcelona|barcelone|lyon|marseille|denmark|danemark|copenhagen|copenhague", "W. Europe Standard Time": "berlin|germany|allemagne|munich|hamburg|rome|italy|italie|milan|switzerland|suisse|geneva|genève|zurich|amsterdam|netherlands|the netherlands|pays-bas|vienna|vienne|austria|autriche|sweden|suède|stockholm|norway|norvège|oslo",
    "Central European Standard Time": "poland|pologne|warsaw|varsovie|croatia|croatie|zagreb", "Central Europe Standard Time": "prague|budapest|hungary|hongrie|serbia|serbie|belgrade", "GTB Standard Time": "greece|grèce|athens|athènes|romania|roumanie|bucharest|bucarest", "FLE Standard Time": "ukraine|kiev|kyiv|finland|finlande|helsinki",
    "Eastern Standard Time": "new york|montreal|montréal|quebec|québec|toronto|ottawa|boston|miami|washington|florida|floride|atlanta|detroit", "Central Standard Time": "chicago|dallas|houston|texas|winnipeg|new orleans", "Mountain Standard Time": "denver|calgary|edmonton|colorado|alberta", "US Mountain Standard Time": "arizona|phoenix",
    "Pacific Standard Time": "los angeles|la|california|californie|san francisco|seattle|vancouver|las vegas|san diego", "Alaskan Standard Time": "alaska|anchorage", "Hawaiian Standard Time": "hawaii|hawaï|honolulu", "Atlantic Standard Time": "halifax|nova scotia|nouvelle-écosse", "Newfoundland Standard Time": "newfoundland|terre-neuve",
    "Central Standard Time (Mexico)": "mexico|mexique|mexico city", "SA Pacific Standard Time": "colombia|colombie|bogota|peru|pérou|lima", "E. South America Standard Time": "brazil|brésil|sao paulo|rio|rio de janeiro", "Argentina Standard Time": "argentina|argentine|buenos aires", "Haiti Standard Time": "haiti|haïti", "SA Western Standard Time": "martinique|guadeloupe|puerto rico",
    "AUS Eastern Standard Time": "sydney|melbourne|australia|australie|canberra", "E. Australia Standard Time": "brisbane", "W. Australia Standard Time": "perth", "New Zealand Standard Time": "new zealand|nouvelle-zélande|auckland|wellington", "UTC": "utc|gmt|greenwich",
}  # fmt: skip


def _plain(text: str) -> str:
    import unicodedata

    s = unicodedata.normalize("NFKD", text.casefold().replace("’", "'"))
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).replace("-", " ").split())


def zone_of(city: str) -> str | None:
    said = re.sub(r"^(?:the|la|le|les) ", "", _plain(city))
    return next((zone for zone, names in _ZONES.items() if said in [re.sub(r"^(?:the|la|le|les) ", "", n) for n in _plain(names).split("|")]), None)


def understood(said: str) -> tuple[str, ...] | None:
    """What is asked, and about whom; None when it is not about the PC."""
    said = " ".join(said.replace("’", "'").split()).strip(" .!?")
    for what, pattern in _ASKS:
        if (m := pattern.fullmatch(said)) is None:
            continue
        got = {k: v for k, v in m.groupdict().items() if v}
        if what == "time in":
            city = next(iter(got.values()), "")
            return (what, city) if zone_of(city) else None  # another place is looked up
        if what == "of one":
            who = (got.get("who") or got.get("who2") or got.get("who3") or "").strip()
            if re.fullmatch(r"(?:it|this|that|my|the|you|apollo|everything|all|my (?:pc|computer)|the (?:pc|computer|system)|windows|[çc]a)", who, _I):
                return None
            asked = next((v for k, v in got.items() if k in ("m", "m2", "m3")), "memory")
            return what, re.sub(r"^(?:the|my|le|la) ", "", who, flags=_I), "memory" if re.match(r"m|ram", asked, _I) else "cpu"
        return (what, "cpu") if what == "heat" and re.search(_CPU.removeprefix(_MY), said, _I) else (what,)
    return None


# -------------------------------------------------------------------- answers


def _card() -> list[str] | None:
    """Name, heat, how busy, memory in use, all its memory: as NVIDIA's own
    program tells it. None on a PC without one."""
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
    if not exe.is_file():
        return None
    try:
        out = subprocess.run([str(exe), "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"], capture_output=True, timeout=6, creationflags=0x08000000).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    row = [c.strip() for c in out.decode("utf-8", "replace").splitlines()[0].split(",")] if out.strip() else []
    return row if len(row) == 5 and all(c.isdigit() for c in row[1:]) else None


def _value(place: str, name: str) -> str:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, place) as key:
            return str(winreg.QueryValueEx(key, name)[0]).strip()
    except OSError:
        return ""


def _card_name() -> str:
    if (row := _card()) is not None:
        return f"{row[0]} with {int(row[4]) / 1024:.0f} GB"
    place = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    return next((n for i in range(6) if (n := _value(rf"{place}\{i:04d}", "DriverDesc")) and "Basic" not in n), "")


def _processor() -> str:
    name = _value(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    return re.sub(r"\((?:R|TM)\)|\bCPU\b|@.*$|\b\d+th Gen\b", "", name).replace("  ", " ").strip()


def _version() -> str:
    place = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    name, build = _value(place, "ProductName") or "Windows", _value(place, "CurrentBuildNumber")
    if build.isdigit() and int(build) >= 22000:
        name = name.replace("Windows 10", "Windows 11")  # that is still written there on 11
    return f"{name}, {_value(place, 'DisplayVersion')} (build {build})".replace(", (", " (")


def uptime(ms: int, now: datetime) -> str:
    from .pc import in_words

    s = ms // 1000
    since = now - timedelta(seconds=s)
    long = in_words(s // 60 * 60) if s < 86400 else f"{s // 86400} day{'s' * (s >= 172800)}" + (f" and {in_words(s % 86400 // 3600 * 3600)}" if s % 86400 >= 3600 else "")
    return f"This PC has been on for {long}, since {since:%A} {since:%H:%M}."


def _size(folder: Path, until: float, sums: dict, name: str) -> None:
    """Its bytes in `sums`, with whether all was counted: links are not
    followed. Noted as it goes: one slow folder keeps nobody waiting."""
    total, left = 0, [str(folder)]
    while left:
        try:
            with os.scandir(left.pop()) as rows:
                for i, e in enumerate(rows):
                    if i % 200 == 0:
                        sums[name] = (total, False)
                        if time.monotonic() > until:
                            return
                    try:
                        if e.is_symlink() or e.is_junction():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            left.append(e.path)
                        else:
                            st = e.stat(follow_symlinks=False)
                            if not st.st_file_attributes & 0x401000:  # only online (OneDrive): takes no space here
                                total += st.st_size
                    except OSError:
                        continue
        except OSError:
            continue
    sums[name] = (total, True)


def _games() -> list[tuple[str, int]]:
    """Steam's games and what each takes, from Steam's own notes."""
    from . import games

    steam, out = games._steam(), []
    if not steam:
        return out
    try:
        noted = (Path(steam) / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
    except OSError:
        noted = ""
    for place in dict.fromkeys([str(steam), *(p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', noted))]):
        for file in (Path(place) / "steamapps").glob("appmanifest_*.acf"):
            try:
                text = file.read_text("utf-8", "replace")
            except OSError:
                continue
            name, size = re.search(r'"name"\s+"([^"]+)"', text), re.search(r'"SizeOnDisk"\s+"(\d+)"', text)
            if name and size:
                out.append((name[1], int(size[1])))
    return list(dict(out).items())


SPACE_S = 15.0
_HIDDEN = re.compile(r"(?:\$.*|System Volume Information|Recovery|Config\.Msi|PerfLogs|Documents and Settings|Users)$", _I)


def _folders() -> dict[str, Path]:
    """What is counted: all that stands at the top of each disk, and in the
    user's own folder, which is where nearly everything is."""
    out: dict[str, Path] = {}
    home = Path.home()
    for top in [Path(f"{c}:\\") for c in "CDEFGH"] + [home, home / "AppData"]:
        try:
            with os.scandir(top) as rows:
                for e in rows:
                    if e.is_dir(follow_symlinks=False) and not e.is_junction() and not e.is_symlink() and not _HIDDEN.match(e.name) and Path(e.path) != home / "AppData":
                        name = e.name if top == home else f"AppData\\{e.name}" if top.name == "AppData" else str(e.path)
                        out[name] = Path(e.path)
        except OSError:
            continue
    return out


def space(most_s: float = SPACE_S) -> str:
    """The biggest things on the disks: folders, and Steam's games by name."""
    from concurrent.futures import ThreadPoolExecutor, wait

    from .pc import disks

    until = time.monotonic() + most_s
    folders = _folders()
    sums: dict[str, tuple[int, bool]] = {}
    pool = ThreadPoolExecutor(12)
    jobs = [pool.submit(_size, p, until, sums, n) for n, p in folders.items()]
    wait(jobs, timeout=most_s + 0.5)
    pool.shutdown(wait=False, cancel_futures=True)
    found = dict(sums)
    games = sorted(_games(), key=lambda g: -g[1])
    big = sorted(((n, s, all_) for n, (s, all_) in found.items() if s > 1e9), key=lambda r: -r[1])[:6]
    if not big:
        return disks()
    said = "The biggest folders: " + ", ".join(f"{n} {'more than ' * (not all_)}{s / 1e9:.0f} GB" for n, s, all_ in big) + "."
    if games and games[0][1] > 1e9:
        said += " The biggest Steam games: " + ", ".join(f"{n} {s / 1e9:.0f} GB" for n, s in games[:3]) + "."
    return f"{said} {disks()}"


class _SystemTime(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint16) for n in ("year", "month", "weekday", "day", "hour", "minute", "second", "ms")]


class _Zone(ctypes.Structure):
    _fields_ = [("bias", ctypes.c_int32), ("std", ctypes.c_wchar * 32), ("std_on", _SystemTime), ("std_bias", ctypes.c_int32), ("day", ctypes.c_wchar * 32), ("day_on", _SystemTime), ("day_bias", ctypes.c_int32), ("key", ctypes.c_wchar * 128), ("fixed", ctypes.c_uint8)]


def _there(zone: str, utc: datetime) -> datetime | None:
    """The time of a place, summer time and all, from Windows' own table."""
    api, tz, i = ctypes.WinDLL("advapi32"), _Zone(), 0
    while api.EnumDynamicTimeZoneInformation(i, ctypes.byref(tz)) == 0:
        if tz.key == zone:
            a, b = _SystemTime(utc.year, utc.month, 0, utc.day, utc.hour, utc.minute, utc.second, 0), _SystemTime()
            if not ctypes.windll.kernel32.SystemTimeToTzSpecificLocalTimeEx(ctypes.byref(tz), ctypes.byref(a), ctypes.byref(b)):
                return None
            return datetime(b.year, b.month, b.day, b.hour, b.minute)
        i += 1
    return None


def time_in(city: str, there: datetime | None, here: datetime) -> str:
    if there is None:
        raise InstantError(f"Windows does not know the time in {city}.")
    name = city.upper() if len(city) < 4 else city.title() if city.islower() else city
    days = (there.date() - here.date()).days
    day = {0: "", 1: ", tomorrow", -1: ", yesterday"}.get(days, "")
    apart = round((there - here.replace(second=0, microsecond=0, tzinfo=None)).total_seconds() / 900) / 4
    hours = f"{abs(apart):g} hour{'s' * (abs(apart) != 1)}"
    return f"It is {there:%H:%M} in {name}{day}: " + (f"{hours} {'later' if apart > 0 else 'earlier'} than here." if apart else "the same as here.")


async def of_one(who: str, what: str) -> str:
    from . import misheard, tuning

    first = await asyncio.to_thread(tuning._all_processes)
    start = time.monotonic()
    if what == "cpu":
        await asyncio.sleep(1.0)
    last = await asyncio.to_thread(tuning._all_processes) if what == "cpu" else first
    passed = max(0.1, time.monotonic() - start)
    sums: dict[str, list[float]] = {}
    for pid, (name, size, used) in last.items():
        row = sums.setdefault(tuning._called(name), [0, 0.0, 0])
        row[0] += size
        row[1] += max(0.0, used - first[pid][2]) / passed / (os.cpu_count() or 1) * 100 if pid in first else 0.0
        row[2] += 1
    asked = _plain(who).replace(" ", "")
    name = next((n for n in sums if _plain(n).replace(" ", "") == asked), None) or next((n for n in sums if len(asked) > 3 and _plain(n).replace(" ", "").startswith(asked)), None)
    if name is None:
        name = next((n for n in sums if len(asked) > 3 and misheard.sound(n) == misheard.sound(who)), None)
    if name is None:
        raise InstantError(f"{who[:1].upper()}{who[1:]} is not running, as far as I can see.")
    size, work, n = sums[name]
    parts = f" in {n} parts" if n > 1 else ""
    return f"{name} uses {work:.0f}% of the processor and {size / 1024**3:.1f} GB of memory." if what == "cpu" else f"{name} uses {size / 1024**3:.1f} GB of memory{parts}."


async def run(session, keys: tuple[str, ...]) -> str:
    from .pc import disks, memory

    what, *more = keys
    if what == "time in":
        utc = datetime.now(timezone.utc)
        return time_in(more[0], await asyncio.to_thread(_there, zone_of(more[0]) or "", utc), datetime.now())
    if what == "of one":
        return await of_one(more[0], more[1])
    if what == "free":
        return await asyncio.to_thread(disks)
    if what == "space":
        if session is not None:
            from . import windows_tasks as tasks

            await tasks.aim(session, "Counting what is on the disks, about 15 seconds")
        return await asyncio.to_thread(space)
    if what == "uptime":
        tick = ctypes.windll.kernel32.GetTickCount64
        tick.restype = ctypes.c_uint64
        return uptime(tick(), datetime.now())
    if what in ("heat", "card use"):
        row = await asyncio.to_thread(_card)
        if row is None:
            raise InstantError("I can only read that from an NVIDIA graphics card, and I found none.")
        name, heat, busy, used, total = row[0].replace("NVIDIA ", ""), *(int(c) for c in row[1:])
        if what == "card use":
            return f"The graphics card is {busy}% busy, with {used / 1024:.1f} of its {total / 1024:.0f} GB in use."
        judged = "that is cool" if heat < 55 else "that is normal" if heat < 80 else "that is hot, but still allowed" if heat < 90 else "that is too hot: close what is heavy and check the fans"
        first = "Windows does not tell me the heat of the processor. " if more == ["cpu"] else ""
        return f"{first}The graphics card ({name}) is at {heat} °C: {judged}."
    if what == "card":
        return f"Your graphics card is a {n}." if (n := await asyncio.to_thread(_card_name)) else "Windows did not say which graphics card this is."
    if what == "processor":
        return f"Your processor is an {_processor()}, with {os.cpu_count()} threads."
    if what == "version":
        return f"This is {_version()}."
    card = await asyncio.to_thread(_card_name)
    return f"{_processor()}; graphics card: {card or 'not known'}; {(await asyncio.to_thread(memory)).split(',')[0]}; {_version()}. {await asyncio.to_thread(disks)}"
