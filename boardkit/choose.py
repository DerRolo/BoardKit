"""Which card comes next. The owner's order gives the direction; the reason for every choice is said."""
import json
import re
from datetime import datetime, timedelta

from .tasks import LONG, OWNED, PRIORITIES, Refused, SHORT, shown, tally

MINUTES = {"kurz": 20, "mittel": 60, "lang": 120}  # least time a sensible step of it takes, its saving included


def mode(no_ue=False, no_gpu=False, only="", light=False, side=False, until=""):
    """side: small work beside the owner, who needs the graphics card"""
    return dict(no_ue=no_ue or side, no_gpu=no_gpu or side, only=only, light=light, side=side, until=ends(until) if until else "")


def tighter(old, no_ue=False, no_gpu=False, only="", light=False, side=False, until=""):
    """new limits come on top of those that hold; only the owner's word for it lifts them (mode())"""
    new = mode(no_ue, no_gpu, only, light, side, "" if until == "offen" else until)
    if new["until"] and old["until"] and new["until"] > old["until"]:
        raise Refused(f"Es gilt schon „bis {datetime.fromisoformat(old['until']):%d.%m. %H:%M}“. Später nur auf ausdrückliches Wort: erst --until offen")
    # both have to fit: a second word narrows the first
    parts = [x for x in (old["only"], new["only"]) if x]
    return {k: "" if k == "until" and until == "offen" else new[k] or old[k] for k in new} | dict(only=" + ".join(dict.fromkeys(parts)))


def ends(clock):
    """the next time the clock shows that; 'Mitternacht' is the next one"""
    now = datetime.now()
    if "T" in clock:
        try:
            return datetime.fromisoformat(clock).replace(tzinfo=None).isoformat(timespec="minutes")
        except ValueError:
            raise Refused(f"„{clock}“ ist kein Zeitpunkt. Möglich: 23:30, Mitternacht oder 2026-12-31T08:00") from None
    if clock.lower() != "mitternacht" and not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", clock):
        raise Refused(f"„{clock}“ ist keine Uhrzeit. Möglich: 23:30 oder Mitternacht")
    h, m = (0, 0) if clock.lower() == "mitternacht" else map(int, clock.split(":"))
    at = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return (at if at > now else at + timedelta(days=1)).isoformat(timespec="minutes")


def words(m):
    out = [w for w, on in (("nur leichte Arbeit", m["light"]), ("Nebenarbeiten", m["side"]), ("ohne UE5", m["no_ue"]), ("ohne Grafikkarte", m["no_gpu"])) if on]
    out += [f"nur {m['only']}"] if m["only"] else []
    out += [f"bis {datetime.fromisoformat(m['until']):%H:%M}"] if m["until"] else []
    return ", ".join(out) or "frei"


def waiting(c):
    return "wartet auf " + ", ".join(c["waits"]) if c["waits"] else ""


def belongs(c, only):
    """a number means that very card or the parts of it, a word its category or the short of it"""
    return only.lower() in (c["id"].lower(), c.get("parent", "").lower()) if re.fullmatch(r"[A-Za-z]+-?\d+[a-z]?(\.\d+)?", only) else only.upper() == c.get("area") or only.lower() in c["category"].lower()


def hindrance(c, m, by=None):
    """why this card cannot be done now, or ''; by: all cards, so that what holds for the big card holds for its parts"""
    f = c["fields"]
    if c["status"] == "Erledigt":
        return "erledigt"
    if c.get("parts"):
        return f"große Karte, dran sind ihre Unterkarten ({tally(c)})"
    big = (by or {}).get(c.get("parent"))
    for k in ("Zurück", "Freigabe"):
        if big and big["fields"].get(k):
            return f"{big['id']} ist zurückgestellt" if k == "Zurück" else f"{big['id']} braucht erst das Ja von {big['fields'][k]}"
    if f.get("Zurück"):
        return "zurückgestellt"
    if m["only"] and not all(belongs(c, x) for x in m["only"].split(" + ")):
        return f"gehört nicht zu {m['only']}"
    if f.get("Freigabe"):
        return f"braucht erst das Ja von {f['Freigabe']}"
    if c["waits"]:
        return waiting(c)
    if c["status"] == "Blockiert":
        return "blockiert: " + f.get("Grund", "kein Grund genannt")
    # what nobody has written down counts as needing it: better a card too few than the editor over the owner's game
    if m["no_ue"] and f.get("UE5") != "nein":
        return "braucht UE5" if f.get("UE5") == "ja" else "Bedarf an UE5 unbekannt"
    if m["no_gpu"] and f.get("GPU") != "keine":
        return "braucht die Grafikkarte" if f.get("GPU") else "Bedarf an der Grafikkarte unbekannt"
    if (m["light"] or m["side"]) and (f.get("Tokens") == "hoch" or f.get("Dauer") == "lang"):
        return "zu groß für diesen Modus"
    # to save, the editor is only started for what is known to be short
    if m["light"] and f.get("UE5") != "nein" and f.get("Dauer") != "kurz":
        return "zu groß für diesen Modus: UE5 und nicht als kurz bekannt"
    if m["side"] and f.get("CPU") == "hoch":
        return "belastet den Rechner zu sehr"
    if m["until"]:
        left = (datetime.fromisoformat(m["until"]) - datetime.now()).total_seconds() / 60
        if left <= 0:
            return "die Endzeit ist erreicht"
        if left < MINUTES.get(f.get("Dauer"), 60):
            return f"passt nicht mehr in {int(left)} Minuten"
    return ""


def order(cards):
    """the owner's order, the same the board shows"""
    return sorted(cards, key=lambda c: (not c["fields"].get("Fest"), PRIORITIES.index(c["priority"]), c["rank"]))


def choose(cards, m, taken=()):
    """what to do next, why, what fits to it, and what was passed over"""
    by = {c["id"]: c for c in cards}
    open_ = order([c for c in cards if c["status"] != "Erledigt"])
    passed, first, why = [], None, ""
    for c in open_:
        stop = hindrance(c, m, by)
        if stop and stop == waiting(c):
            # what it waits for is pulled forward, however low it stands itself and whatever it belongs to
            before = next((d for d in needed(c, by) if not hindrance(d, m | {"only": ""}, by)), None)
            if before:
                first, why = before, f"Voraussetzung für {c['id']} ({c['priority']})"
                break
        if not stop:
            first = c
            why = "fest an die erste Stelle gesetzt" if c["fields"].get("Fest") else f"höchste ausführbare Karte in „{c['priority']}“"
            break
        passed.append((c["id"], c["title"], stop))
    fits = []
    if first:
        fits = [c for c in open_ if c["id"] != first["id"] and c["category"] == first["category"] and not hindrance(c, m, by)
                and c["fields"].get("UE5", "") == first["fields"].get("UE5", "")][:4]
    return dict(first=first, why=why, fits=fits, passed=passed, owed=ahead(taken) >= 2)


def needed(c, by, seen=None):
    """everything a card waits for, the deepest first"""
    seen = seen if seen is not None else {c["id"]}
    for n in c["waits"] + [p["id"] for p in c.get("parts", []) if p["status"] != "Erledigt"]:
        if n in by and n not in seen:
            seen.add(n)
            yield from needed(by[n], by, seen)
            yield by[n]


def ahead(taken):
    """how many of the last cards were taken out of turn, one after the other"""
    n = 0
    for t in reversed(list(taken)):
        if not t.get("ahead"):
            break
        n += 1
    return n


class Session:
    """what the working AI is doing; lives beside the list and can be lost without harm"""
    FRESH = timedelta(minutes=45)
    NONE = dict(mode=mode(), task="", at="", taken=[], seen={})

    def __init__(self, board):
        self.board, self.file = board, board.own / "session.json"

    def read(self):
        try:
            s = self.NONE | json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            s = dict(self.NONE)
        s["active"] = bool(s["task"] and s["at"]) and datetime.now() - datetime.fromisoformat(s["at"]) < self.FRESH
        return s

    def write(self, alive=False, **what):
        """alive: work on the task itself, not only a look at the list or a new mode"""
        s = self.read() | what | (dict(at=datetime.now().isoformat(timespec="seconds")) if alive else {})
        s.pop("active", None)
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
        new.replace(self.file)

    def looked(self, cards):
        """remembers what the AI was shown, so that it cannot write over what the owner changed since"""
        self.write(seen=self.read()["seen"] | {c["id"]: {k: shown(c, k) for k in SHORT + LONG} | {"Text": c["text"]} for c in cards})

    def put(self, name, values, who, why=""):
        """a change by the AI: only of what it has seen as it stands now"""
        c, seen = self.board.find(self.board.read(), name), self.read()["seen"]
        old = seen.get(c["id"])
        if old is None:
            if any(shown(c, k) not in ("", v) for k, v in values.items()):
                raise Refused(f"{c['id']} wurde noch nicht angesehen, erst: show {c['id']}")
            old = {}
        if values.get("Siehe"):
            raise Refused("Zusammengeführt wird mit: merge <Dublette> <Karte>")
        held = [k for k in values if k in OWNED and shown(c, k) != values[k]]
        if held and not why:
            raise Refused(f"{', '.join(held)} gehört {self.board.owner}. Nur auf dessen Wort: --why \"was gesagt wurde\"")
        try:
            self.board.put(c["id"], values, who, expect={k: old[k] for k in values if k in old}, why=why)
        finally:
            self.looked([self.board.find(self.board.read(), c["id"])])  # after a clash too: the message named the new value

    def add(self, text, who, values, parent, why=""):
        """a new card: where it stands among the others is the owner's as well"""
        if values.get("Siehe"):
            raise Refused("Zusammengeführt wird mit: merge <Dublette> <Karte>")
        held = [k for k in ("Fest", "Rang") if values.get(k)]
        if held and not why:
            raise Refused(f"{', '.join(held)} gehört {self.board.owner}. Nur auf dessen Wort: --why \"was gesagt wurde\"")
        name = self.board.add(text, who, values, parent)["id"]
        self.looked([self.board.find(self.board.read(), name)])
        return name

    def text(self, name, new, who):
        c = self.board.find(self.board.read(), name)
        old = self.read()["seen"].get(c["id"], {}).get("Text")
        if old is None:
            raise Refused(f"{c['id']} wurde noch nicht angesehen, erst: show {c['id']}")
        self.board.text(c["id"], new, old, who)
        self.looked([self.board.find(self.board.read(), c["id"])])

    def take(self, name, reason, who):
        """begins a card; one out of turn needs a reason, and after two in a row the owner's own comes first"""
        s, cards = self.read(), self.board.read()
        c = self.board.find(cards, name)
        best = choose(cards, s["mode"], s["taken"])
        stop = hindrance(c, s["mode"], {x["id"]: x for x in cards})
        begun = [x["id"] for x in cards if x["status"] == "In Arbeit" and x["id"] != c["id"]]
        most = self.board.set.get("max_begun", 0)
        if most and len(begun) >= most and c["status"] != "In Arbeit":
            raise Refused(f"Es sind schon {len(begun)} Karten angefangen ({', '.join(begun)}), mehr als {most} nie. Erst eine davon zu Ende bringen")
        # what the chosen card needs may lie outside of what the mode is limited to
        if stop and not (best["first"] and best["first"]["id"] == c["id"]):
            raise Refused(f"{c['id']} geht jetzt nicht: {stop}")
        # going on with what was begun is not taking something out of turn
        out = bool(best["first"]) and best["first"]["id"] != c["id"] and c["status"] != "In Arbeit"
        if out and not reason:
            raise Refused(f"An der Reihe ist {best['first']['id']} ({best['why']}). Wer {c['id']} vorzieht, nennt den Grund")
        if out and best["owed"]:
            raise Refused(f"Zweimal nacheinander wurde vorgezogen, jetzt ist {best['first']['id']} dran")
        self.board.put(c["id"], {"Status": "In Arbeit"}, who, why=reason)
        if out:
            self.board.log(who, kind="ahead", id=c["id"], text=f"{c['id']} vor {best['first']['id']}: {reason}")
        self.looked([self.board.find(self.board.read(), c["id"])])
        self.write(alive=True, task=c["id"], taken=(s["taken"] + [dict(id=c["id"], ahead=out)] * (c["status"] != "In Arbeit" or (bool(best["first"]) and best["first"]["id"] == c["id"])))[-10:])
        return c
