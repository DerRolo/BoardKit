"""The same list, the same rules, without a browser. For the working AI."""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import feedback, newproject
from .choose import Session, choose, hindrance, mode, order, tighter, words
from .tasks import Board, PRIORITIES, Refused, STATES, tally, words_of
from .server import serve


def main():
    for out in (sys.stdout, sys.stderr):
        out.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="board")
    p.add_argument("--project", default="", help="folder with board.json; otherwise this one or one above it")
    p.add_argument("--who", default="KI")
    s = p.add_subparsers(dest="do", required=True)
    x = s.add_parser("serve"); x.add_argument("--no-browser", action="store_true")
    x = s.add_parser("list"); x.add_argument("--status", choices=STATES); x.add_argument("--priority", choices=PRIORITIES); x.add_argument("--category", default=""); x.add_argument("--find", default=""); x.add_argument("--all", action="store_true")
    x = s.add_parser("show"); x.add_argument("id")
    x = s.add_parser("next"); x.add_argument("--passed", action="store_true", help="also name what was passed over")
    x = s.add_parser("mode"); x.add_argument("--free", action="store_true", help="lifts every limit; only on the owner's word"); x.add_argument("--no-ue", action="store_true"); x.add_argument("--no-gpu", action="store_true"); x.add_argument("--only", default=""); x.add_argument("--light", action="store_true"); x.add_argument("--side", action="store_true"); x.add_argument("--until", default="")
    x = s.add_parser("take"); x.add_argument("id"); x.add_argument("--why", default="")
    x = s.add_parser("set"); x.add_argument("id"); x.add_argument("values", nargs="+", help="Feld=Wert, leer nimmt weg"); x.add_argument("--why", default="")
    x = s.add_parser("add"); x.add_argument("text"); x.add_argument("values", nargs="*"); x.add_argument("--parent"); x.add_argument("--why", default="")
    x = s.add_parser("note"); x.add_argument("id"); x.add_argument("text")
    x = s.add_parser("done"); x.add_argument("id"); x.add_argument("--proof", required=True)
    x = s.add_parser("reopen"); x.add_argument("id"); x.add_argument("--why", required=True)
    x = s.add_parser("merge"); x.add_argument("id"); x.add_argument("into")
    x = s.add_parser("unmerge"); x.add_argument("id")
    x = s.add_parser("tick"); x.add_argument("id"); x.add_argument("part", help="its number or the beginning of its text"); x.add_argument("--open", action="store_true")
    x = s.add_parser("text"); x.add_argument("id"); x.add_argument("text")
    x = s.add_parser("archive"); x.add_argument("id")
    x = s.add_parser("unarchive"); x.add_argument("id")
    x = s.add_parser("feedback", help="new notes from the game, fitting cards, notes that are done with"); x.add_argument("--no-pictures", action="store_true")
    x = s.add_parser("init", help="set a new or existing project up; overwrites nothing"); x.add_argument("folder"); x.add_argument("--name", default=""); x.add_argument("--owner", default="Besitzer"); x.add_argument("--port", type=int, default=0)
    for name in ("undo", "check", "number", "handover", "pause", "guide"):
        s.add_parser(name)
    a = p.parse_args()
    try:
        if a.do == "init":
            root, port, wrote, kept = newproject.init(a.folder, a.name, a.owner, a.port)
            print(f"Projekt eingerichtet: {root} (Port {port})")
            print("Geschrieben: " + (", ".join(wrote) or "nichts") + ("\nSchon da, unverändert: " + ", ".join(kept) if kept else ""))
            return 0
        start = Path(a.project or os.getcwd()).resolve()
        root = next((d for d in [start, *start.parents] if (d / "board.json").exists()), None)
        if root is None:
            raise Refused(f"Keine board.json in {start} oder darüber")
        if a.do == "serve":
            return serve(root, not a.no_browser)
        if a.do == "guide":
            b = Board(root)
            print(newproject.fill((newproject.TEMPLATE / "AI_GUIDE.md").read_text(encoding="utf-8"), b.set["name"], b.owner))
            return 0
        return run(Board(root), a)
    except (Refused, OSError, ValueError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 1


def pairs(values):
    out = {}
    for v in values:
        k, eq, w = v.partition("=")
        if not eq:
            raise Refused(f"„{v}“: erwartet wird Feld=Wert")
        out[k] = w
    return out


def short(c):
    f = c["fields"]
    need = " ".join(f"{k}={f[k]}" for k in ("UE5", "GPU", "Tokens", "Dauer", "Prüfstufe") if f.get(k))
    part = f"  (Teil von {c['parent']})" if c.get("parent") else f"  ({tally(c)})" if c.get("parts") else ""
    return f"{c['id']:6} {c['priority']:6} {c['status']:13} {c['category']}: {c['title']}" + part + (f"  [{need}]" if need else "")


def run(b, a):
    session, cards = Session(b), b.read()
    by = {c["id"]: c for c in cards}
    if a.do == "list":
        hit = [c for c in order(cards) + (order(b.away().values()) if a.all else []) if (a.all or a.status or c["status"] != "Erledigt") and (not a.status or c["status"] == a.status) and (not a.priority or c["priority"] == a.priority)
               and a.category.lower() in c["category"].lower() and a.find.lower() in words_of(c)]
        print("\n".join(short(c) + ("" if c["id"] in by else "  (im Archiv)") for c in hit) or "nichts")
    elif a.do == "show":
        c = b.find(cards, a.id)
        session.looked([c])
        print("\n".join(b.lines()[0][c["line"]:c["end"]]))
        print(f"-> {short(c)}; Abschnitt: {c['section']}; {hindrance(c, session.read()['mode'], by) or 'ausführbar'}")
        for p in c["parts"]:
            print(f"   Unterkarte {p['id']} {p['priority']} {p['status']}: {p['title']}")
    elif a.do == "next":
        s = session.read()
        best = choose(cards, s["mode"], s["taken"])
        print(f"Modus: {words(s['mode'])}")
        if s["task"] in by and by[s["task"]]["status"] == "In Arbeit":
            stop = hindrance(by[s["task"]], s["mode"], by)
            print(f"Angefangen: {s['task']} {by[s['task']]['title']} (zuletzt {s['at']}). " + (f"Jetzt nicht weiter daran: {stop}. Stand als Notiz festhalten" if stop else "Erst den Stand in Git und in der Liste ansehen, dann dort weiter"))
        for c in cards:
            if c["status"] == "In Arbeit" and c["id"] != s["task"]:
                print(f"Liegt angefangen da: {c['id']} {c['title']}. Weitermachen (take) oder den Stand festhalten und Status zurücksetzen")
        for c in cards:
            if c["parts"] and c["status"] != "Erledigt" and all(p["status"] == "Erledigt" for p in c["parts"]):
                print(f"Alle Unterkarten fertig, jetzt abschließen: done {c['id']} --proof \"...\"")
        if best["first"]:
            print(f"Dran: {short(best['first'])}\n  Grund: {best['why']}" + ("; zweimal wurde vorgezogen, jetzt nur diese" if best["owed"] else ""))
            if best["first"]["fields"].get("Nächster Schritt"):
                print("  Nächster Schritt: " + best["first"]["fields"]["Nächster Schritt"])
            print("Passt dazu, falls derselbe Lauf es mit abdeckt:\n  " + "\n  ".join(map(short, best["fits"])) if best["fits"] else "Nichts Passendes zum Bündeln")
        else:
            print("Nichts ist gerade ausführbar")
        for name, title, why in best["passed"] if a.passed or not best["first"] else best["passed"][:5]:
            print(f"Übergangen: {name} {title}: {why}")
    elif a.do == "mode":
        m = tighter(mode() if a.free else session.read()["mode"], a.no_ue, a.no_gpu, a.only, a.light, a.side, a.until)
        session.write(mode=m)
        print(f"Modus: {words(m)}" + (f", Ende {m['until']}" if m["until"] else ""))
    elif a.do == "feedback":
        feedback.show(b, cards, not a.no_pictures)
    elif a.do == "take":
        c = session.take(a.id, a.why, a.who)
        print("Begonnen: " + short(c) + ("" if c["fields"].get("Abnahme") else f"\nAbnahme fehlt. Jetzt festlegen, woran man sieht, dass es fertig ist: set {c['id']} Abnahme=\"...\""))
    elif a.do == "set":
        values = pairs(a.values)
        if values.get("Status") == "Erledigt":
            raise Refused(f"Erledigt wird eine Karte nur mit Nachweis: done {a.id} --proof \"...\"")
        if values.get("Status") == "In Arbeit":
            raise Refused(f"Begonnen wird eine Karte mit: take {a.id}")
        session.put(a.id, values, a.who, a.why)
        session.write(alive=a.id == session.read()["task"])
        print(short(b.find(b.read(), a.id)))
    elif a.do == "add":
        print("Angelegt: " + session.add(a.text, a.who, pairs(a.values), a.parent, a.why))
    elif a.do == "note":
        b.note(a.id, a.text, a.who)
        session.write(alive=a.id == session.read()["task"])
    elif a.do == "tick":
        c = next((c for c in cards if c["id"] == a.id), None) or b.find(cards, a.id)
        hit = [x["text"] for x in c["subs"] if x["id"] == a.part] or [x["text"] for x in c["subs"] if x["text"].startswith(a.part)]
        if len(hit) != 1:
            raise Refused(f"{c['id']}: „{a.part}“ passt auf {len(hit)} Teilaufgaben")
        b.tick(c["id"], hit[0], not a.open, a.who)
    elif a.do == "text":
        session.text(a.id, a.text, a.who)
    elif a.do == "archive":
        b.put_away(a.id, a.who)
    elif a.do == "unarchive":
        b.take_back(a.id, a.who)
    elif a.do == "done":
        c = b.find(cards, a.id)
        # what was merged into it is done with it, so its parts count too
        left = [("" if d is c else d["id"] + ": ") + x["text"][:60] for d in cards if b.leads(by, d["id"]) == c["id"] for x in d["subs"] if x["box"] != "x"]
        if left:
            raise Refused(f"{c['id']} hat offene Teilaufgaben: " + "; ".join(left))
        if c["fields"].get("Freigabe"):
            raise Refused(f"{c['id']} braucht erst das Ja von {c['fields']['Freigabe']}")
        if not c["fields"].get("Abnahme"):
            raise Refused(f"{c['id']} hat keine Abnahme, erst festlegen: set {c['id']} Abnahme=\"...\"")
        session.put(c["id"], {"Status": "Erledigt", "Nachweis": a.proof}, a.who)
        if session.read()["task"] == c["id"]:
            session.write(alive=True, task="")
        print(f"Erledigt: {c['id']}")
    elif a.do == "reopen":
        b.reopen(a.id, a.why, a.who)
    elif a.do == "merge":
        b.merge(a.id, a.into, a.who)
    elif a.do == "unmerge":
        b.split_off(a.id, a.who)
    elif a.do == "undo":
        e = b.undo(a.who)
        print(f"Zurückgenommen bei {e['id']}: {json.dumps(e.get('new', e.get('text')), ensure_ascii=False)}")
    elif a.do == "check":
        bad = b.faults(cards)
        print("\n".join(f"{i or '-'}: {t}" for i, t in bad) or f"{len(cards)} Karten, nichts zu bemängeln")
        return 1 if bad else 0
    elif a.do == "number":
        print(b.number_all(a.who)["text"])
    elif a.do == "pause":
        session.write(task="")
    elif a.do == "handover":
        # a night's work goes past midnight
        s, since = session.read(), (datetime.now() - timedelta(hours=24)).isoformat()
        log = [e for e in b.history(1000) if e["at"] >= since]
        all_ = b.away() | by
        done = [e["id"] for e in log if e["kind"] == "set" and e["new"].get("Status") == "Erledigt" and all_.get(e["id"], {}).get("status") == "Erledigt"]
        best = choose(cards, s["mode"], s["taken"])
        print(f"Modus: {words(s['mode'])}")
        print("Erledigt in den letzten 24 Stunden:" + ("".join(f"\n  {n} | Nachweis: {all_[n]['fields'].get('Nachweis', 'fehlt')}" for n in dict.fromkeys(done)) or " nichts"))
        # only what was touched in that time: the whole column would be the list once more
        now = dict.fromkeys(e["id"] for e in log if by.get(e.get("id"), {}).get("status") == "Prüfung offen")
        print("Gebaut, Prüfung offen:" + ("".join(f"\n  {n} | {by[n]['fields'].get('Nächster Schritt') or by[n]['title']}" for n in now) or " nichts"))
        for e in log:
            if e["kind"] == "ahead":
                print("Vorgezogen: " + e["text"])
        for c in cards:
            if c["status"] == "Blockiert":
                print(f"Blockiert: {c['id']} | {c['fields'].get('Grund', 'kein Grund genannt')}")
        for c in cards:
            if c["fields"].get("Frage") and c["status"] != "Erledigt":
                print(f"Frage an {b.owner}: {c['id']} | {c['fields']['Frage']}")
        print("Nächster Schritt: " + (f"{best['first']['id']} | {best['first']['fields'].get('Nächster Schritt') or best['first']['title']}" if best["first"] else "nichts ausführbar"))
    return 0
