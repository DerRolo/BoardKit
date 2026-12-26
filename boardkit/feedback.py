"""Notes the game writes while the owner plays: which are new, which cards fit, which are done with. Reads only, deletes nothing."""
import math
import re
from collections import Counter

from .tasks import Refused, words_of

FIELD = "Rückmeldung"
STAMP = re.compile(r"\d{4}-(\d\d)-(\d\d)_(\d\d-\d\d-\d\d)$")
# a card names a note in full, as day and time (25_20-09-25) or in old texts by the time alone
NAMED = re.compile(r"(?<![\d-])(?:(?:\d{4}-\d\d-)?(\d\d)_)?(\d\d-\d\d-\d\d)(?![\d-])")
PART = re.compile(r"(?:^|\s{2,})([A-ZÄÖÜ][\wäöüß]*): ")
COMMON = set("nicht haben sollte sollen könnte können müssen einfach irgendwie vielleicht wieder schon wenn dann auch oder aber immer etwas diese dieser dieses einen einer eine kann wird werden wurde mehr noch ganz sein sind habe hier beim dass etwa damit über alle alles ohne unter nach mich mein macht machen ständig bereits gerade genau richtig jetzt scheinbar sogar jeder jedes normale komme kommt ganze zeit finde gesehen sehen sehe habe gefühl keine ahnung weiter erst wegen brauche braucht drin drauf davor".split())


def notes(board):
    """all notes, the oldest first"""
    conf = board.set.get("feedback")
    if not conf:
        raise Refused('In board.json fehlt "feedback": {"folder": "Ordner der Rückmeldungen"}')
    folder, out = board.root / conf["folder"], []
    if not folder.is_dir():
        raise Refused(f"Den Ordner {folder} gibt es nicht")
    for f in sorted(folder.iterdir()):
        m = STAMP.match(f.stem)
        if not m or f.suffix.lower() != ".txt":
            continue
        said, facts = [], {}
        for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            bits = PART.split(line)
            if facts or (len(bits) > 1 and not bits[0].strip() and bits[1] == conf.get("starts", "Ort")):
                facts |= {k: v.strip() for k, v in zip(bits[1::2], bits[2::2])}
            elif line.strip():
                said.append(line.strip())
        picture = f.with_suffix(".png")
        out.append(dict(name=f.stem, short=f"{m[2]}_{m[3]}", day=m[2], time=m[3], text=" ".join(said), facts={k: facts[k] for k in conf.get("keep", ["Ort", "Uhrzeit", "Version", "FPS"]) if k in facts},
                        files=[p for p in (f, picture) if p.exists()], picture=picture if picture.exists() else None))
    return out


def known(board, all_, cards):
    """the cards each note stands in, a merged one counts as the card it went into"""
    where = {n["name"]: [] for n in all_}
    by = board.away() | {c["id"]: c for c in cards if c["id"]}
    for c in list(by.values()) + [c for c in cards if not c["id"]]:
        named = NAMED.findall(c["fields"].get(FIELD, "")) + NAMED.findall(words_of(c))
        end = by.get(board.leads(by, c["id"]), c)
        for n in all_:
            if any(time == n["time"] and day in ("", n["day"]) for day, time in named) and end not in where[n["name"]]:
                where[n["name"]].append(end)
    return where


def stems(text):
    # shortcut: the first six letters stand for a word, compounds (Fensterbretter, Bretter) do not meet; split them when suggestions miss too often
    return {w[:6] for w in re.findall(r"[a-zäöüß]{4,}", text.lower()) if w not in COMMON}


def fitting(note, cards, most=3):
    """open cards that share rare words with the note, the best first; the title says more than a long text below it"""
    said = stems(note["text"])
    bags = [(c, stems(c["title"]), stems(words_of(c))) for c in cards if c["id"] and c["status"] != "Erledigt"]
    often = Counter(w for _, title, all_ in bags for w in title | all_)
    worth = []
    for c, title, all_ in bags:
        weigh = lambda words: sum(math.log(len(bags) / often[w]) for w in words)
        worth.append((weigh(said & title) + 0.3 * weigh((said & all_) - title), c["id"], c))
    return [c for v, _, c in sorted(worth, key=lambda x: (-x[0], x[1]))[:most] if v > 2.5]


def sheets(board, new, most=2):
    """the pictures of the new notes on one or two overviews"""
    from PIL import Image, ImageDraw
    with_picture = [n for n in new if n["picture"]]
    if not with_picture:
        return []
    count = 1 if len(with_picture) <= 6 else most
    per, out = math.ceil(len(with_picture) / count), []
    across = 2 if per <= 4 else 3 if per <= 9 else math.ceil(math.sqrt(per))
    wide, high = 2400 // across, 2400 // across * 9 // 16
    for old in board.own.glob("feedback_*.jpg"):
        old.unlink()
    for i in range(0, len(with_picture), per):
        some = with_picture[i:i + per]
        sheet = Image.new("RGB", (wide * across, high * math.ceil(len(some) / across)))
        for k, n in enumerate(some):
            at = (k % across * wide, k // across * high)
            try:
                with Image.open(n["picture"]) as p:
                    p = p.convert("RGB")
                    p.thumbnail((wide - 4, high - 4))
                    sheet.paste(p, at)
            except OSError:
                pass
            pen = ImageDraw.Draw(sheet)
            pen.rectangle((*at, at[0] + 86, at[1] + 16), fill=(0, 0, 0))
            pen.text((at[0] + 4, at[1] + 3), n["short"], fill=(255, 255, 0))
        file = board.own / f"feedback_{i // per + 1}.jpg"
        sheet.save(file, quality=88)
        out.append(file)
    return out


def show(board, cards, pictures=True):
    all_ = notes(board)
    where = known(board, all_, cards)
    new = [n for n in all_ if not where[n["name"]]]
    for n in new:
        print(f"\n{n['short']}{'  (Bild)' if n['picture'] else ''}\n  {n['text'] or '(keine Notiz)'}\n  " + "  ".join(f"{k}: {v}" for k, v in n["facts"].items()))
        for c in fitting(n, cards):
            print(f"  passt vielleicht: {c['id']} {c['title'][:90]}")
    print(f"\n{len(new)} neu, {len(all_) - len(new)} schon eingetragen" + (f". Eintragen: set <Karte> {FIELD}=\"{new[0]['short']}\"" if new else ""))
    if pictures and new:
        try:
            for file in sheets(board, new):
                print(f"Bilder: {file}")
        except ImportError:
            print("Keine Übersicht der Bilder: das Paket Pillow fehlt")
    gone = [n for n in all_ if where[n["name"]] and all(c["status"] == "Erledigt" for c in where[n["name"]])]
    if gone:
        print(f"\n{len(gone)} könnten gelöscht werden, alle ihre Karten sind erledigt. Vorher prüfen, gelöscht wird hier nichts:")
        for n in gone:
            print(f"  {', '.join(p.name for p in n['files'])}  ({', '.join(c['id'] or 'ohne Nummer' for c in where[n['name']])})")
