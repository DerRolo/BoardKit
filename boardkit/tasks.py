"""Reads the Markdown list and changes single lines of it. Nothing else in the file is ever touched."""
import json
import os
import re
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

PRIORITIES = ["Hoch", "Mittel", "Bald", "Später"]
STATES = ["Offen", "In Arbeit", "Prüfung offen", "Blockiert", "Erledigt"]
BOX = {"Offen": " ", "In Arbeit": "~", "Prüfung offen": "~", "Blockiert": " ", "Erledigt": "x"}
# short values share one line below the task, longer ones have a line of their own
SHORT = ["Priorität", "Rang", "Status", "Kategorie", "UE5", "GPU", "Tokens", "Dauer", "Braucht", "Fest", "Zurück", "Freigabe", "Siehe", "CPU", "Programme", "Unterbrechbar", "Tags", "Prüfstufe", "Gehört zu"]
LONG = ["Abnahme", "Prüfungen", "Nächster Schritt", "Grund", "Nachweis", "Frage", "Regression", "Rückmeldung"]
ALLOWED = {"Priorität": PRIORITIES, "Status": STATES, "UE5": ["ja", "nein"], "GPU": ["keine", "mittel", "hoch"],
           "Tokens": ["niedrig", "mittel", "hoch"], "Dauer": ["kurz", "mittel", "lang"], "Fest": ["ja"], "Zurück": ["ja"],
           "CPU": ["gering", "hoch"], "Unterbrechbar": ["ja", "nein"], "Prüfstufe": ["schnell", "sichtbar", "Kern"]}
# the order is the owner's: the AI changes these only on their word
OWNED = ["Priorität", "Rang", "Fest", "Zurück", "Freigabe"]
ITEM = re.compile(r"^(\s*)([-*]) \[([ xX~])\] (.*)$")
NEXT = re.compile(r"^<!-- board: next=(\d+) -->$")


class Refused(Exception):
    """the change was not made; the text says why in words for the owner"""


class Clash(Refused):
    """somebody else changed the same value meanwhile"""


class Board:
    def __init__(self, project):
        self.root = Path(project).resolve()
        self.set = json.loads((self.root / "board.json").read_text(encoding="utf-8"))
        self.file = self.root / self.set["tasks"]
        self.archive = self.root / self.set["archive"]
        self.owner = self.set.get("owner", "Besitzer")
        self.allowed = ALLOWED | {"Freigabe": [self.owner]}
        # what a box says that has no status beside it
        self.plain = {" ": "Offen", "~": self.set.get("begun", "In Arbeit"), "x": "Erledigt"}
        self.own = self.root / ".board"
        self.own.mkdir(exist_ok=True)
        # category -> short, label, symbol, color; without them every new card is a T
        self.areas = self.set.get("areas", {})
        shorts = "|".join(a["short"] for a in self.areas.values()) or "(?!)"
        self.id = re.compile(r"^(\W{0,2})((?:(?:" + "|".join(self.set["id_prefixes"]) + r")\d+[a-z]?|(?:" + shorts + r")-\d+)(?:\.\d+)?)\b(?![-\w])")

    # reading

    def lines(self, file=None):
        """the lines without their ends, the end the file uses, and a possible mark at its start"""
        raw = (file or self.file).read_bytes()
        mark = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        text = raw[len(mark):].decode("utf-8")
        end = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
        return text.replace("\r\n", "\n").split("\n"), end, mark

    def stamp(self):
        s = self.file.stat()
        return f"{s.st_mtime_ns}-{s.st_size}"

    def read(self, file=None):
        cards = self.parse(self.lines(file)[0])
        away = self.away() if file is None else {}
        by = away | {c["id"]: c for c in cards}
        self.family(cards, by)
        for c in cards:
            # what the big card waits for its parts wait for too
            ends = [self.leads(by, n) for n in c["needs"] + (by[c["parent"]]["needs"] if c["parent"] in by else [])]
            c["waits"] = list(dict.fromkeys(n for n in ends if n not in by or by[n]["status"] != "Erledigt"))
        return cards

    def away(self):
        """the archived cards by number, the newest of each"""
        return {c["id"]: c for c in self.parse(self.lines(self.archive)[0])} if self.archive.exists() else {}

    def family(self, cards, by):
        """which cards are parts of which; a part merged into another card counts as that one, an archived one still counts"""
        for c in cards:
            c["parent"] = self.leads(by, c["fields"].get("Gehört zu", ""))
            c["parts"] = []
        for c in by.values():
            big = by.get(self.leads(by, c["fields"].get("Gehört zu", "")))
            part = by.get(self.leads(by, c["id"]))
            if big and part and part is not big and "parts" in big and part["id"] not in [p["id"] for p in big["parts"]]:
                big["parts"].append({k: part[k] for k in ("id", "title", "status", "priority", "rank")})
        for c in cards:
            c["parts"].sort(key=lambda p: (PRIORITIES.index(p["priority"]), p["rank"]))

    def may_belong(self, cards, name, to):
        """one level only: a part has no parts"""
        by = self.away() | {c["id"]: c for c in cards}
        if to not in {c["id"] for c in cards}:
            raise Refused(f"{to} liegt im Archiv" if to in by else f"{to} gibt es nicht")
        big = self.itself(cards, to)
        if to == name:
            raise Refused("Eine Karte kann nicht zu sich selbst gehören")
        if big["fields"].get("Gehört zu"):
            raise Refused(f"{to} ist selbst Unterkarte von {big['fields']['Gehört zu']}. Es gibt nur eine Ebene")
        if big["status"] == "Erledigt":
            raise Refused(f"{to} ist schon erledigt, erst wieder öffnen")
        self.family(cards, by)
        if name and next(c for c in cards if c["id"] == name)["parts"]:
            raise Refused(f"{name} hat selbst Unterkarten. Es gibt nur eine Ebene")

    @staticmethod
    def leads(by, name):
        """the card a number stands for today: a merged one stands for the one it went into"""
        seen = set()
        while name in by and name not in seen and by[name]["fields"].get("Siehe"):
            seen.add(name)
            name = by[name]["fields"]["Siehe"]
        return name

    def parse(self, lines):
        cards, section, card, fence, field = [], "", None, False, None
        self.stray, loose = [], self.set.get("loose", r"^\s*[-*] \**(Noch )?[Oo]ffen\b|(Nachweis|Prüfer|Messung|Bilder) (steht|stehen) aus\b")
        for i, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                fence = not fence
            if fence:
                continue
            if line.startswith("#"):
                section, card = line.lstrip("# ").strip(), None
                continue
            m = ITEM.match(line)
            if m and not m[1]:
                named = self.id.match(m[4])
                text = m[4][named.end():].lstrip(" |:.*").rstrip() if named else m[4].rstrip()
                card = dict(id=named[2] if named else "", line=i, end=i + 1, section=section, box=m[3].lower(), text=text, lead=m[4][:len(m[4].rstrip()) - len(text)], fields={}, at={}, twice=[], subs=[], notes=[])
                cards.append(card)
                field = None
            elif card and (line.startswith((" ", "\t")) or not line.strip()):
                if not line.strip():
                    continue
                card["end"] = i + 1
                if field and not m and not line.lstrip().startswith(("- ", "* ")) and wide(line) > wide(lines[field[1]]):
                    # a value that goes on in the next line
                    field[2] = i + 1
                    continue
                field = None
                if m:
                    named = self.id.match(m[4])
                    card["subs"].append(dict(line=i, done=m[3].lower() == "x", box=m[3].lower(), text=m[4], id=named[2] if named else ""))
                    continue
                plain = line.strip().removeprefix("- ")
                key, _, value = plain.partition(": ")
                if key == "Karte" or key in LONG:
                    field = [key, i, i + 1]
                    card["at"].setdefault(key, []).append(field)
                else:
                    card["notes"].append(plain)
            else:
                card = None
            if not card and (m[3] in " ~" if m else re.search(loose, line)):
                self.stray.append((i + 1, title(m[4] if m else line.strip(" -*"))))
        for place, c in enumerate(cards):
            for key, spans in c["at"].items():
                said = [" ".join(l.strip() for l in lines[a:b]).removeprefix("- ").partition(": ")[2].strip() for _, a, b in spans]
                if key != "Karte":
                    c["fields"][key] = " / ".join(x for x in said if x)
                    continue
                for part in "; ".join(said).split(";"):
                    k, eq, v = part.partition("=")
                    if eq and k.strip():
                        if k.strip() in c["fields"]:
                            c["twice"].append(k.strip())
                        c["fields"][k.strip()] = v.strip()
            self.complete(c, place)
        return cards

    def complete(self, c, place):
        """what the card says itself, otherwise what the project says about its section"""
        f, bad = c["fields"], [f"{k} steht mehrmals in der Zeile „Karte“, es gilt das letzte" for k in c["twice"]]
        for key, words in self.allowed.items():
            if key in f and f[key] not in words:
                bad.append(f"{key}: „{f[key]}“ kennt das Board nicht")
        plan = next((s for s in self.set["sections"] if c["section"].startswith(s["starts"])), {})
        by_id = next((v for k, v in self.set["categories"].items() if re.fullmatch(k + r"\d+[a-z]?(\.\d+)?", c["id"])), None) or next((k for k, a in self.areas.items() if c["id"].startswith(a["short"] + "-")), None)
        c["priority"] = f.get("Priorität") if f.get("Priorität") in PRIORITIES else plan.get("priority", "Bald")
        c["category"] = f.get("Kategorie") or by_id or plan.get("category", "Sonstiges")
        c["area"] = self.areas.get(c["category"], {}).get("short", "")
        c["status"] = f["Status"] if f.get("Status") in STATES and BOX[f["Status"]] == c["box"] else self.plain[c["box"]]
        if f.get("Status") in STATES and BOX[f["Status"]] != c["box"]:
            bad.append(f"Kästchen [{c['box']}] und Status „{f['Status']}“ passen nicht zusammen, es gilt das Kästchen")
        try:
            c["rank"] = float(f["Rang"])
        except (KeyError, ValueError):
            # without a place of its own: behind all that have one, what is begun before what is new
            c["rank"] = 1e6 + place + (c["status"] == "Offen") * 1e6
        c["needs"] = [x.strip() for x in f.get("Braucht", "").split(",") if x.strip()]
        c["title"] = title(c["text"])
        c["bad"] = bad

    def find(self, cards, name):
        """follows cards that were merged into another one"""
        by = {c["id"]: c for c in cards}
        end = self.leads(by, name)
        if end not in by:
            away = self.away()
            end = self.leads(away | by, name)
            if end not in by:
                raise Refused(f"{end} liegt im Archiv" if end in away else f"{end} gibt es nicht")
        if by[end]["fields"].get("Siehe"):
            raise Refused(f"{name} verweist im Kreis")
        if sum(c["id"] == end for c in cards) > 1:
            raise Refused(f"{end} gibt es mehrmals in der Liste. Erst im Texteditor klären, bis dahin wird daran nichts geändert")
        return by[end]

    def itself(self, cards, name):
        """like find, but a merged card does not quietly stand for the other one"""
        c = self.find(cards, name)
        if c["id"] != name:
            raise Refused(f"{name} ging in {c['id']} auf. {c['id']} ändern oder {name} erst wieder trennen")
        return c

    # writing

    @contextmanager
    def alone(self):
        """one writer at a time, board and command line alike"""
        lock, until = self.own / "lock", time.time() + 10
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except (FileExistsError, PermissionError):
                try:
                    if time.time() - lock.stat().st_mtime > 30:  # its owner was cut off, no write takes that long
                        lock.unlink()
                        continue
                except OSError:
                    pass
                if time.time() > until:
                    raise Refused("Die Aufgabenliste wird gerade von jemand anderem geschrieben")
                time.sleep(0.05)
        try:
            yield
        finally:
            lock.unlink(missing_ok=True)

    def write(self, lines, end, mark, before, file=None):
        """whole or not at all; before: stamp of the file the lines came from"""
        file = file or self.file
        new = file.with_name(file.name + ".new")
        with open(new, "wb") as f:
            f.write(mark + end.join(lines).encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        if before is not None and self.stamp() != before:
            new.unlink()
            raise Clash("Die Datei wurde im selben Augenblick von außen geändert")
        for wait in (0.05, 0.2, 0.5, 1, 0):
            try:
                os.replace(new, file)
                return
            except PermissionError:  # an editor or virus scanner holds it for a moment
                if not wait:
                    new.unlink(missing_ok=True)
                    raise Refused("Die Aufgabenliste ist gesperrt, ist sie in einem anderen Programm offen?")
                time.sleep(wait)

    def change(self, work, who, tries=5):
        """work(lines, cards) changes lines and returns what to log; repeated on the new text when somebody else was faster"""
        with self.alone():
            for left in range(tries, 0, -1):
                before = self.stamp()
                lines, end, mark = self.lines()
                if at := unclosed(lines):
                    raise Refused(f"Nur lesen: {at}")
                old = self.parse(lines)
                log = work(lines, old)
                after = log.pop("after", None)
                have = {c["id"] for c in self.parse(lines) if c["id"]}
                lost = {c["id"] for c in old if c["id"]} - have - set(log.pop("moved", []))
                if lost:
                    raise Refused(f"Abgelehnt: Dabei wären Karten verloren gegangen ({', '.join(sorted(lost))})")
                try:
                    self.write(lines, end, mark, before)
                except Clash:
                    if left == 1:
                        raise
                    continue
                if after:
                    after()
                return self.log(who, **log)

    def log(self, who, **what):
        entry = dict(at=datetime.now().isoformat(timespec="seconds"), who=who, **what)
        with open(self.own / "log.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def history(self, last=200):
        file = self.own / "log.jsonl"
        out = []
        for line in file.read_text(encoding="utf-8").splitlines()[-last:] if file.exists() else []:
            try:
                out.append(json.loads(line))
            except ValueError:  # cut off in the middle of a write
                continue
        return out

    def put(self, name, values, who, expect=None, why="", undoes=None, others=None):
        """values: field -> new value, "" takes it away; expect: field -> value the writer saw"""
        def work(lines, cards):
            c = self.itself(cards, name)
            seen = {}
            for key, new in values.items():
                if key not in SHORT + LONG:
                    raise Refused(f"„{key}“ ist kein Feld")
                if new and key in self.allowed and new not in self.allowed[key]:
                    raise Refused(f"{key}: „{new}“ geht nicht. Möglich: {', '.join(self.allowed[key])}")
                if any(x in new for x in ("\n", "\r")) or (key in SHORT and ";" in new):
                    raise Refused(f"{key}: Zeilenumbruch und Strichpunkt gehen hier nicht")
                now = shown(c, key)
                if expect and key in expect and now != expect[key] and now != new:
                    self.log(who, kind="clash", id=c["id"], field=key, seen=expect[key], now=now, wanted=new)
                    raise Clash(f"{c['id']}: {key} steht inzwischen auf „{now or 'leer'}“, gewollt war „{new or 'leer'}“. Beides steht im Verlauf")
                seen[key] = now
            if "Braucht" in values:
                self.no_circle(cards, c["id"], [x.strip() for x in values["Braucht"].split(",") if x.strip()])
            if values.get("Gehört zu"):
                self.may_belong(cards, c["id"], values["Gehört zu"])
                self.no_circle(cards, c["id"], c["needs"], values["Gehört zu"])
            self.family(cards, self.away() | {x["id"]: x for x in cards})
            left = [p["id"] for p in c["parts"] if p["status"] != "Erledigt"]
            if values.get("Status") == "Erledigt" and left:
                raise Refused(f"{c['id']} ist erst fertig, wenn alle Unterkarten es sind. Offen: {', '.join(left)}")
            # the places a move gave to other cards go with it, where nobody has moved them since
            back = [(x, {"Rang": others[x["id"]][0]}) for x in cards if x["id"] in (others or {}) and x is not c and x["fields"].get("Rang", "") == others[x["id"]][1]]
            # a part that is open again opens its big card
            big = next((x for x in cards if x["id"] == c["parent"] and x["status"] == "Erledigt" and not x["fields"].get("Siehe")), None)
            back += [(big, {"Status": "Offen"})] if big and "Status" in values and values["Status"] != "Erledigt" and "Gehört zu" not in values else []
            for x, v in sorted([(c, values)] + back, key=lambda p: -p[0]["line"]):
                self.store(lines, x, v)
            return dict(kind="set", id=c["id"], old=seen, new=dict(values), why=why, **(dict(undoes=undoes) if undoes else {}))
        return self.change(work, who)

    def store(self, lines, c, values):
        """changes these fields where they stand and leaves every other line and word of the card alone"""
        values = dict(values)
        if "Status" in values:
            m = ITEM.match(lines[c["line"]])
            state = values["Status"] or "Offen"
            lines[c["line"]] = f"{m[1]}{m[2]} [{BOX[state]}] {m[4]}"
            values["Status"] = "" if state == self.plain[BOX[state]] else state
        edits, new = [], []
        short = {k: v for k, v in values.items() if k not in LONG and v != c["fields"].get(k, "")}
        if short:
            spans = c["at"].get("Karte", [])
            parts = [p.strip() for _, a, b in spans for p in " ".join(l.strip() for l in lines[a:b]).removeprefix("- ").partition(": ")[2].split(";") if p.strip()]
            kept = []
            for p in parts:
                k = p.partition("=")[0].strip()
                if k not in short or "=" not in p:
                    kept.append(p)
                elif short[k]:
                    kept.append(f"{k}={short.pop(k)}")
            kept += [f"{k}={v}" for k, v in short.items() if v and not any(p.startswith(k + "=") for p in kept)]
            line = ["  - Karte: " + "; ".join(kept)] if kept else []
            if spans:
                edits += [(a, b, line if n == 0 else []) for n, (_, a, b) in enumerate(spans)]
            else:
                new += line
        behind = max((b for spans in c["at"].values() for _, _, b in spans), default=c["line"] + 1)
        late = []
        for k in LONG:
            if k in values and values[k] != c["fields"].get(k, ""):
                line = [f"  - {k}: {values[k]}"] if values[k] else []
                if k in c["at"]:
                    edits += [(a, b, line if n == 0 else []) for n, (_, a, b) in enumerate(c["at"][k])]
                else:
                    late += line
        if behind == c["line"] + 1:
            new, late = new + late, []
        edits += [(c["line"] + 1, c["line"] + 1, new), (behind, behind, late)]
        for a, b, text in sorted(edits, key=lambda e: e[:2], reverse=True):
            lines[a:b] = text

    def no_circle(self, cards, name, needs, big=None):
        """big: the card it is about to become a part of"""
        all_ = self.away() | {c["id"]: c for c in cards}
        by = {c["id"]: [self.leads(all_, n) for n in (needs if c["id"] == name else c["needs"])] for c in cards}
        own = {n: list(v) for n, v in by.items()}
        for c in cards:
            to = self.leads(all_, big if big and c["id"] == name else c["fields"].get("Gehört zu", ""))
            if to in by and to != c["id"] and not c["fields"].get("Siehe"):
                # the big card ends after its parts, and they begin after what it waits for
                by[to].append(c["id"])
                by[c["id"]] += own[to]
        for n in needs:
            if n not in all_:
                raise Refused(f"{n} gibt es nicht")

        def walk(x, path):
            if x in path:
                raise Refused("Die Karten warten im Kreis aufeinander: " + " → ".join(path + [x]))
            if x not in free:
                for n in by.get(x, []):
                    walk(n, path + [x])
                free.add(x)
        free = set()
        walk(name, [])

    def move(self, name, priority, before, who, expect=None):
        """puts a card into a column, in front of the card named before or at its end; other cards only get a place where one is missing"""
        if priority not in PRIORITIES:
            raise Refused(f"Die Priorität „{priority}“ gibt es nicht")

        def work(lines, cards):
            me = self.itself(cards, name)
            if expect and me["priority"] not in (expect.get("Priorität", me["priority"]), priority):
                self.log(who, kind="clash", id=me["id"], field="Priorität", seen=expect["Priorität"], now=me["priority"], wanted=priority)
                raise Clash(f"{me['id']}: Priorität steht inzwischen auf „{me['priority']}“, gewollt war „{priority}“. Beides steht im Verlauf")
            # the fixed ones have an order of their own above all others
            fixed = bool(me["fields"].get("Fest"))
            column = sorted((c for c in cards if c["priority"] == priority and c["id"] != me["id"] and c["status"] != "Erledigt" and bool(c["fields"].get("Fest")) == fixed), key=lambda c: c["rank"])
            ahead = next((c for c in cards if c["id"] == before), None)
            at = next((i for i, c in enumerate(column) if c["id"] == before), len(column))
            if before and at == len(column):
                # dropped among the other kind it comes as near as it can, everything else has gone from under the mouse
                if not ahead or ahead["priority"] != priority or ahead["status"] == "Erledigt":
                    raise Clash(f"{before} steht nicht mehr in „{priority}“. Bitte noch einmal verschieben")
                at = len(column) if fixed else 0
            places, low = {}, 0
            # cards without a place of their own stand behind all others in the order of the file: those above now get one
            for c in column[:at]:
                low = c["rank"] if c["rank"] < 1e6 else low + 100
                if c["rank"] >= 1e6:
                    places[c["id"]] = low
            high = min(column[at]["rank"], low + 200) if at < len(column) else low + 200
            if high - low < 0.02:
                places = {c["id"]: (n if n <= at else n + 1) * 100 for n, c in enumerate(column, 1)}
                low, high = at * 100, (at + 2) * 100
            old = {"Priorität": me["priority"], "Rang": me["fields"].get("Rang", "")}
            new = {"Priorität": priority, "Rang": number((low + high) / 2)}
            # from the end of the file upwards, so that the numbers of the lines still to come stay true
            for c in sorted(column + [me], key=lambda c: -c["line"]):
                if c is me:
                    self.store(lines, c, new)
                elif c["id"] in places:
                    self.store(lines, c, {"Rang": number(places[c["id"]])})
            others = {c["id"]: [c["fields"].get("Rang", ""), number(places[c["id"]])] for c in column if c["id"] in places}
            return dict(kind="set", id=me["id"], old=old, new=new, why="verschoben", others=others)
        return self.change(work, who)

    def undo(self, who):
        """takes back the newest change of priority, place or status, unless somebody changed it again since"""
        log = self.history(2000)
        gone = {e.get("undoes") for e in log}
        for n in range(len(log) - 1, -1, -1):
            e = log[n]
            name = f"{e['at']} {e.get('id')} {json.dumps(e.get('new'), ensure_ascii=False)}"
            if e["kind"] == "merge" and e["who"] == who and e["id"] in {c["id"] for c in self.read() if c["fields"].get("Siehe") == e["into"]}:
                return self.split_off(e["id"], who)
            if e["kind"] == "set" and not e.get("undoes") and name not in gone and e["who"] == who:
                try:
                    if any(c["id"] == e["id"] and c["fields"].get("Siehe") for c in self.read()):
                        raise Refused(f"{e['id']} wurde inzwischen zusammengeführt, erst wieder trennen")
                    return self.put(e["id"], e["old"], who, expect=e["new"], why="rückgängig", undoes=name, others=e.get("others"))
                except Refused:
                    # said once; the next time an older one is reached
                    self.log(who, kind="kept", id=e["id"], undoes=name, text="ließ sich nicht zurücknehmen")
                    raise
        raise Refused("Es gibt nichts rückgängig zu machen")

    def add(self, text, who, values=None, parent=None):
        text, values = " ".join(text.split()), dict(values or {})
        if not text:
            raise Refused("Die Aufgabe braucht einen Text")

        def work(lines, cards):
            if parent:
                c = self.find(cards, parent)
                lines.insert(c["end"], f"  - [ ] {text}")
                return dict(kind="part", id=c["id"], text=text)
            big = None
            if values.get("Gehört zu"):
                self.may_belong(cards, "", values["Gehört zu"])
                big = self.itself(cards, values["Gehört zu"])
                if self.areas and not values.get("Kategorie"):
                    values["Kategorie"] = big["category"]
            elif self.areas and values.get("Kategorie") not in self.areas:
                raise Refused("Eine neue Karte braucht einen Bereich: Kategorie=" + " | ".join(self.areas))
            name = self.fresh(lines, cards, values.get("Kategorie"), big)
            head = self.inbox(lines)
            inside = [c for c in cards if c["section"].startswith(self.set["inbox"])]
            at = max((c["end"] for c in inside), default=head + 1)
            lines.insert(at, f"- [ ] {name} {text}")
            c = next(c for c in self.parse(lines) if c["id"] == name)
            for key, v in values.items():
                if key not in SHORT + LONG or (key in self.allowed and v and v not in self.allowed[key]) or any(x in v for x in "\r\n") or (key in SHORT and ";" in v):
                    raise Refused(f"{key}={v} geht nicht")
            self.store(lines, c, {k: v for k, v in values.items() if v})
            return dict(kind="add", id=name, text=text)
        return self.change(work, who)

    def inbox(self, lines):
        """the line of the heading new cards come under; made where it is missing"""
        head = next((i for i, l in enumerate(lines) if l.startswith("#") and l.lstrip("# ").startswith(self.set["inbox"])), None)
        if head is not None:
            return head
        if lines and lines[0].startswith("# "):
            lines[1:1] = ["", "## " + self.set["inbox"]]
            return 2
        lines[0:0] = ["## " + self.set["inbox"], "", ""]
        return 0

    def fresh(self, lines, cards, category=None, big=None):
        """a number that was never used: the counter stands in the list itself. A part is called like its big card, with a dot"""
        ids = [c["id"] for c in cards] + list(self.away())
        if big and self.areas:
            # a number the log knows was given once, even where its card is gone
            ids += [e.get("id", "") for e in self.history(0)]
            return f"{big['id']}.{max([int(x.rpartition('.')[2]) for x in ids if x.rpartition('.')[0] == big['id']], default=0) + 1}"
        area = self.areas.get(category, {}).get("short")
        used = [int(m[1]) for x in ids if (m := re.fullmatch(r"(?:T|[A-Z]+-)(\d+)", x))]
        at = next((i for i, l in enumerate(lines) if NEXT.match(l)), None)
        n = max([int(NEXT.match(lines[at])[1]) if at is not None else 1] + [u + 1 for u in used])
        text = f"<!-- board: next={n + 1} -->"
        if at is None:
            while lines and not lines[-1].strip():
                lines.pop()
            lines += ["", text, ""]
        else:
            lines[at] = text
        return f"{area}-{n}" if area else f"T{n:03d}"

    def number_all(self, who):
        """gives every card without a number one"""
        def work(lines, cards):
            named = []
            for c in cards:
                if not c["id"]:
                    name = self.fresh(lines, cards)
                    m = ITEM.match(lines[c["line"]])
                    lines[c["line"]] = f"{m[1]}{m[2]} [{m[3]}] {name} {m[4]}"
                    c["id"] = name
                    named.append(name)
            return dict(kind="number", id="", text=f"{len(named)} Karten nummeriert")
        return self.change(work, who)

    def text(self, name, new, expect, who):
        new = " ".join(new.split())

        def work(lines, cards):
            c = self.find(cards, name)
            if c["text"] != expect.rstrip():
                self.log(who, kind="clash", id=c["id"], field="Text", seen=expect, now=c["text"], wanted=new)
                raise Clash(f"{c['id']}: Der Text wurde inzwischen geändert. Beide Fassungen stehen im Verlauf")
            if not new:
                raise Refused("Die Aufgabe braucht einen Text")
            m = ITEM.match(lines[c["line"]])
            # bold that began before the text stays only where its end is still there
            lead = c["lead"] if (c["lead"] + new).count("**") % 2 == 0 else c["lead"].replace("**", "")
            lines[c["line"]] = f"{m[1]}{m[2]} [{m[3]}] {lead}{new}"
            return dict(kind="text", id=c["id"], old=c["text"], new=new)
        return self.change(work, who)

    def note(self, name, text, who):
        text = " ".join(text.split())

        def work(lines, cards):
            c = self.find(cards, name)
            lines.insert(c["end"], "  - " + text)
            return dict(kind="note", id=c["id"], text=text)
        if not text or text.partition(": ")[0] in LONG + ["Karte"]:
            raise Refused("Die Notiz ist leer oder beginnt wie ein Feld")
        return self.change(work, who)

    def tick(self, name, text, done, who):
        def work(lines, cards):
            # a part of a merged card is ticked where it stands
            c = next((c for c in cards if c["id"] == name), None) or self.find(cards, name)
            s = next((s for s in c["subs"] if s["text"] == text), None)
            if s is None:
                raise Clash("Diese Teilaufgabe wurde inzwischen geändert")
            m = ITEM.match(lines[s["line"]])
            lines[s["line"]] = f"{m[1]}{m[2]} [{'x' if done else ' '}] {m[4]}"
            return dict(kind="tick", id=c["id"], text=text[:80], done=done)
        return self.change(work, who)

    def merge(self, double, into, who):
        """the double stays with all it says and leads to the other card; the higher priority wins"""
        def work(lines, cards):
            a, b = self.itself(cards, double), self.find(cards, into)
            if a["id"] == b["id"]:
                raise Refused("Das ist dieselbe Karte")
            self.family(cards, self.away() | {c["id"]: c for c in cards})
            if a["parts"]:
                raise Refused(f"{a['id']} hat Unterkarten, erst diese umhängen: {', '.join(p['id'] for p in a['parts'])}")
            if b["status"] == "Erledigt":
                raise Refused(f"{b['id']} ist schon erledigt. Tritt der Fehler wieder auf: {b['id']} wieder öffnen und dann zusammenführen")
            up = a["priority"] if PRIORITIES.index(a["priority"]) < PRIORITIES.index(b["priority"]) else ""
            # what needs the owner's yes or answer still needs it
            lent = {k: a["fields"][k] for k in ("Freigabe", "Frage") if a["fields"].get(k) and not b["fields"].get(k)}
            # the lower one in the file first, so that the lines of the other stay where they are
            for c in sorted((a, b), key=lambda c: -c["line"]):
                if c is a:
                    self.store(lines, a, {"Siehe": b["id"], "Status": "Erledigt"})
                else:
                    lines.insert(b["end"], "  - " + belongs(a))
                    self.store(lines, b, ({"Priorität": up} if up else {}) | lent)
            now = self.parse(lines)
            self.no_circle(now, b["id"], next(c["needs"] for c in now if c["id"] == b["id"]))
            return dict(kind="merge", id=a["id"], into=b["id"], status=a["status"], priority=b["priority"], raised=up, lent=lent, text=f"zusammengeführt mit {b['id']}")
        return self.change(work, who)

    def split_off(self, double, who):
        """takes a merge back, with all it did to the other card"""
        def work(lines, cards):
            a = next((c for c in cards if c["id"] == double), None)
            if not a or not a["fields"].get("Siehe"):
                raise Refused(f"{double} ist nicht zusammengeführt")
            other = a["fields"]["Siehe"]
            was = next((e for e in reversed(self.history(0)) if e["kind"] == "merge" and e["id"] == double and e["into"] == other), {})
            b = next((c for c in cards if c["id"] == other), None)
            for c in sorted([a] + [b] * bool(b), key=lambda c: -c["line"]):
                if c is a:
                    self.store(lines, a, {"Siehe": "", "Status": was.get("status", "Offen")})
                    continue
                note = next((i for i in range(b["line"], b["end"]) if lines[i].strip() == "- " + belongs(a)), None)
                if note:
                    del lines[note]
                    b = next(c for c in self.parse(lines) if c["id"] == other)
                if was.get("raised") and b["priority"] == was["raised"]:
                    self.store(lines, b, {"Priorität": was["priority"]})
                    b = next(c for c in self.parse(lines) if c["id"] == other)
                lent = was.get("lent") or {}
                lent = {"Freigabe": lent} if isinstance(lent, str) else lent
                self.store(lines, b, {k: "" for k, v in lent.items() if b["fields"].get(k) == v})
            return dict(kind="unmerge", id=double, text=f"wieder eigenständig, war bei {other}")
        return self.change(work, who)

    def reopen(self, name, why, who):
        c = self.find(self.read(), name)
        if c["id"] != name and c["status"] != "Erledigt":
            raise Refused(f"{name} ging in {c['id']} auf, und das ist noch offen. Für sich allein: erst trennen")
        values = {"Status": "Offen"}
        if c["status"] == "Erledigt":
            old = c["fields"].get("Nachweis")
            values["Regression"] = f"{datetime.now():%d.%m.%Y}: {why or 'wieder aufgetreten'}" + (f" (war erledigt mit: {old})" if old else "") + (f" / davor {c['fields']['Regression']}" if c["fields"].get("Regression") else "")
        return self.put(c["id"], values, who, why=why)

    def put_away(self, name, who):
        """moves a finished card into the archive: written there first, so that an abort can only double it"""
        def work(lines, cards):
            c = next((c for c in cards if c["id"] == name), None)
            if c is None:
                raise Refused(f"{name} gibt es nicht")
            if c["status"] != "Erledigt":
                raise Refused(f"{name} ist noch nicht erledigt")
            # there the section is no longer known, so the card says itself what it had from it
            self.store(lines, c, {k: shown(c, k) for k in ("Priorität", "Kategorie") if not c["fields"].get(k)})
            c = next(x for x in self.parse(lines) if x["id"] == name)
            old, end, mark = self.lines(self.archive) if self.archive.exists() else (["# Archiv der erledigten Aufgaben", ""], "\n", b"")
            # left over from an abort it is the same word for word; an older one of that number stays beside the new
            if not any(old[x["line"]:x["end"]] == lines[c["line"]:c["end"]] for x in self.parse(old)):
                while old and not old[-1].strip():
                    old.pop()
                self.write(old + ([""] if not ITEM.match(old[-1]) and len(old) < 3 else []) + lines[c["line"]:c["end"]] + [""], end, mark, None, self.archive)
            del lines[c["line"]:c["end"]]
            return dict(kind="archive", id=name, text=c["title"], moved=[name])
        return self.change(work, who)

    def take_back(self, name, who):
        """a card out of the archive"""
        def work(lines, cards):
            old, end, mark = self.lines(self.archive) if self.archive.exists() else ([], "\n", b"")
            c = next((c for c in reversed(self.parse(old)) if c["id"] == name), None)
            if c is None:
                raise Refused(f"{name} liegt nicht im Archiv")
            here = next((x for x in cards if x["id"] == name), None)
            if here and lines[here["line"]:here["end"]] != old[c["line"]:c["end"]]:
                raise Refused(f"{name} steht schon in der Liste, mit anderem Inhalt. Im Archiv bleibt alles, wie es ist")
            if not here:
                head = self.inbox(lines)
                lines[head + 1:head + 1] = old[c["line"]:c["end"]]
            # taken out there only when it stands here, and before anybody else may write
            del old[c["line"]:c["end"]]
            return dict(kind="unarchive", id=name, text=c["title"], after=lambda: self.write(old, end, mark, None, self.archive))
        return self.change(work, who)

    def faults(self, cards):
        """what is wrong with the list, for the owner"""
        out, ids = [], [c["id"] for c in cards if c["id"]]
        known = {*ids, *self.away()}
        if at := unclosed(self.lines()[0]):
            out.append(("", at))
        for x in sorted({i for i in ids if ids.count(i) > 1}):
            out.append((x, "Die Nummer gibt es mehrmals"))
        out += [("", f"Offenes ohne Karte (Zeile {n}): {t}") for n, t in self.stray]
        for c in cards:
            if not c["id"]:
                out.append(("", f"Ohne Nummer (Zeile {c['line'] + 1}): {c['title']}"))
            out += [(c["id"], b) for b in c["bad"]]
            up = c["fields"].get("Gehört zu")
            if up and next((x["fields"].get("Gehört zu") for x in cards if x["id"] == up), ""):
                out.append((c["id"], f"{up} ist selbst eine Unterkarte, es gibt nur eine Ebene"))
            left = [p["id"] for p in c.get("parts", []) if p["status"] != "Erledigt"]
            if c["status"] == "Erledigt" and left and not c["fields"].get("Siehe"):
                out.append((c["id"], f"steht auf erledigt, aber offen sind noch {', '.join(left)}"))
            for n in c["needs"] + [c["fields"][k] for k in ("Siehe", "Gehört zu") if c["fields"].get(k)]:
                if n not in known:
                    out.append((c["id"], f"verweist auf {n}, das es nicht gibt"))
            try:
                self.no_circle(cards, c["id"], [n for n in c["needs"] if n in known])
            except Refused as e:
                out.append((c["id"], str(e)))
        return out


def wide(line):
    return len(line) - len(line.lstrip())


def unclosed(lines):
    """a code block without an end hides every card behind it: then the list is only read"""
    at = [i for i, l in enumerate(lines) if l.lstrip().startswith("```")]
    return f"Der Codeblock ab Zeile {at[-1] + 1} ist nicht geschlossen, die Karten danach fehlen im Board" if len(at) % 2 else ""


def belongs(c):
    return f"Dazu gehört {c['id']}: {c['title']}"


def shown(c, key):
    """the value a reader sees, whether written down or taken from the section"""
    return {"Priorität": c["priority"], "Status": c["status"], "Kategorie": c["category"]}.get(key, c["fields"].get(key, ""))


def words_of(c):
    """all a card says, for the search"""
    return " ".join([c["id"], c["text"], c["category"], *c["notes"], *(s["text"] for s in c["subs"]), *c["fields"].values()]).lower()


def tally(c):
    """how many parts of a big card are finished, or ''"""
    return f"{sum(p['status'] == 'Erledigt' for p in c['parts'])} von {len(c['parts'])} fertig" if c.get("parts") else ""


def number(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def title(text):
    """the first few words, up to where the explaining begins"""
    plain = re.sub(r"[*`]", "", text).strip()
    m = re.search(r"(?<=\w{3})(?:[.:] |; )|\s\((?=[^)]*\d)|\sStand \d", plain)
    short = plain[:m.start()] if m and m.start() > 5 else plain
    return short if len(short) <= 100 else short[:97].rsplit(" ", 1)[0] + " …"
