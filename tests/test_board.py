"""python -m unittest discover -s tests"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from boardkit import feedback
from boardkit.choose import Session, belongs, choose, hindrance, mode, tighter
from boardkit.server import serve
from boardkit.tasks import Board, Clash, Refused, tally

LIST = """# Aufgaben

Freitext mit [Link](x.md) und Umlauten: äöüß
<!-- ein Kommentar -->

## 1. Figur
- [ ] F1 Kamera springt: beim Hocken
  - Karte: Priorität=Hoch; Rang=100; UE5=ja; GPU=hoch
  - Notiz mit Einzelheiten
  - [ ] F1a erster Teil
  - [x] zweiter Teil
- [~] F2 Laufen
  - Karte: Priorität=Mittel; Eigenes=bleibt; UE5=ja
  - Abnahme: 30 Sekunden ohne Schleife

| Tabelle | bleibt |
|---|---|

## 2. Werkzeuge
- [ ] T001 Parser prüfen
  - Karte: Priorität=Später; UE5=nein; GPU=keine; Tokens=niedrig; Dauer=kurz
- [ ] Ohne Nummer
- [x] F3 Schon fertig

```
- [ ] kein Auftrag, nur ein Beispiel
```

## Neu eingegangen

Ende
"""
SET = dict(name="Probe", tasks="TASKS.md", archive="archive.md", id_prefixes=["F", "T"], inbox="Neu eingegangen", port=18770, owner="Micha",
           categories={"F": "Figur"}, sections=[{"starts": "1. Figur", "priority": "Bald"}, {"starts": "2. Werk", "category": "Werkzeuge", "priority": "Später"}])


class NewProject(unittest.TestCase):
    def test_init_writes_once_and_keeps_what_is_there(self):
        from boardkit import newproject
        with tempfile.TemporaryDirectory() as d:
            root = Path(d, "Neu ä")
            root.mkdir()
            (root / "CLAUDE.md").write_bytes(b"# Mine\r\n")
            _, port, wrote, _ = newproject.init(root, "", "Micha")
            self.assertIn("board.json", wrote)
            guide = (root / "CLAUDE.md").read_bytes()
            self.assertTrue(guide.startswith(b"# Mine\r\n\r\n## Aufgabenboard"))
            self.assertNotIn(b"{kit}", guide)
            b = Board(root)
            self.assertEqual(b.read(), [])
            _, again, wrote, _ = newproject.init(root, "", "Micha")
            self.assertEqual((wrote, again), ([], port))
            self.assertEqual((root / "CLAUDE.md").read_bytes(), guide)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name, "Mein Projekt ä")
        self.root.mkdir()
        (self.root / "board.json").write_text(json.dumps(SET), encoding="utf-8")
        (self.root / "TASKS.md").write_bytes(LIST.encode("utf-8"))
        self.b = Board(self.root)

    def tearDown(self):
        self.dir.cleanup()

    def card(self, name):
        return self.b.find(self.b.read(), name)

    def text(self):
        return (self.root / "TASKS.md").read_bytes().decode("utf-8")

    def changed(self, before):
        """lines that are gone and lines that are new"""
        a, b = before.split("\n"), self.text().split("\n")
        return [x for x in a if x not in b], [x for x in b if x not in a]


class Reading(Base):
    def test_cards(self):
        cards = self.b.read()
        self.assertEqual([c["id"] for c in cards], ["F1", "F2", "T001", "", "F3"])
        self.assertEqual((cards[0]["title"], cards[0]["priority"], cards[0]["category"], cards[0]["status"]), ("Kamera springt", "Hoch", "Figur", "Offen"))
        self.assertEqual([(s["id"], s["done"]) for s in cards[0]["subs"]], [("F1a", False), ("", True)])
        self.assertEqual((cards[4]["status"], cards[4]["category"], cards[4]["priority"]), ("Erledigt", "Figur", "Später"))


class Writing(Base):
    def test_only_the_lines_of_the_card_change(self):
        before = self.text()
        self.b.put("F1", {"Priorität": "Mittel"}, "a")
        self.assertEqual(self.changed(before), (["  - Karte: Priorität=Hoch; Rang=100; UE5=ja; GPU=hoch"], ["  - Karte: Priorität=Mittel; Rang=100; UE5=ja; GPU=hoch"]))

    def test_unknown_fields_and_line_ends_stay(self):
        (self.root / "TASKS.md").write_bytes(b"\xef\xbb\xbf" + LIST.replace("\n", "\r\n").encode("utf-8"))
        self.b.put("F2", {"Status": "Prüfung offen"}, "a")
        raw = (self.root / "TASKS.md").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertIn("Eigenes=bleibt", raw.decode("utf-8"))
        self.assertEqual(self.card("F2")["status"], "Prüfung offen")
        self.assertIn("  - Abnahme: 30 Sekunden ohne Schleife", self.text())

    def test_status_and_back(self):
        before = self.text()
        for s in ("Blockiert", "Prüfung offen", "Erledigt", "In Arbeit", "Offen"):
            self.b.put("F1", {"Status": s}, "a")
            self.assertEqual(self.card("F1")["status"], s)
        self.assertEqual(self.text(), before)

    def test_edit_in_a_text_editor_is_kept(self):
        self.b.put("F1", {"Priorität": "Bald"}, "a")
        p = self.root / "TASKS.md"
        p.write_text(self.text().replace("Notiz mit Einzelheiten", "Von Hand geändert"), encoding="utf-8", newline="\n")
        self.b.put("F1", {"Priorität": "Hoch"}, "a")
        self.assertIn("Von Hand geändert", self.text())

    def test_two_writers(self):
        self.b.put("F1", {"Status": "In Arbeit"}, "KI")
        self.b.put("F1", {"Priorität": "Mittel"}, "Micha", expect={"Priorität": "Hoch"})
        self.assertEqual((self.card("F1")["status"], self.card("F1")["priority"]), ("In Arbeit", "Mittel"))
        with self.assertRaises(Clash):
            self.b.put("F1", {"Priorität": "Später"}, "KI", expect={"Priorität": "Hoch"})
        self.assertEqual(self.card("F1")["priority"], "Mittel")
        clash = self.b.history()[-1]
        self.assertEqual((clash["now"], clash["wanted"]), ("Mittel", "Später"))

    def test_many_writers_at_once(self):
        words, bad = [f"Notiz {n}" for n in range(24)], []

        def write(mine):
            try:
                for w in mine:
                    Board(self.root).note("F1", w, "x")
            except Exception as e:
                bad.append(e)
        threads = [threading.Thread(target=write, args=(words[n::4],)) for n in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(bad, [])
        self.assertEqual(sorted(n for n in self.card("F1")["notes"] if n.startswith("Notiz ") and n[6:].isdigit()), sorted(words))

    def test_change_from_outside_in_the_same_moment(self):
        real, once = self.b.write, []

        def write(*a, **k):
            if not once:
                once.append(1)
                p = self.root / "TASKS.md"
                p.write_text(self.text().replace("Ende\n", "Ende, von außen ergänzt\n"), encoding="utf-8", newline="\n")
            return real(*a, **k)
        self.b.write = write
        self.b.put("F1", {"Priorität": "Bald"}, "a")
        self.assertIn("Ende, von außen ergänzt", self.text())
        self.assertEqual(self.card("F1")["priority"], "Bald")

    def test_abort_while_writing(self):
        import boardkit.tasks as t
        before, real = self.text(), t.os.replace
        t.os.replace = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt())
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.b.put("F1", {"Priorität": "Bald"}, "a")
        finally:
            t.os.replace = real
        self.assertEqual(self.text(), before)
        self.b.put("F1", {"Priorität": "Bald"}, "a")  # the lock is free again

    def test_unreadable_list_is_not_overwritten(self):
        p = self.root / "TASKS.md"
        p.write_bytes(b"- [ ] F1 kaputt \xff\xfe\n")
        with self.assertRaises(ValueError):
            self.b.put("F1", {"Priorität": "Bald"}, "a")
        self.assertEqual(p.read_bytes(), b"- [ ] F1 kaputt \xff\xfe\n")

    def test_no_word_of_a_card_is_lost(self):
        p = self.root / "TASKS.md"
        p.write_text(self.text().replace("  - Notiz mit Einzelheiten\n", "  - Frage: Die erste?\n  - Notiz mit Einzelheiten\n  - Frage: Die zweite,\n    die weitergeht?\n").replace("GPU=hoch", "GPU=hoch; nur ein Wort"), encoding="utf-8", newline="\n")
        self.assertEqual(self.card("F1")["fields"]["Frage"], "Die erste? / Die zweite, die weitergeht?")
        before = self.text()
        self.b.put("F1", {"Priorität": "Bald", "Grund": "darum"}, "a")
        gone, new = self.changed(before)
        self.assertEqual((len(gone), new), (1, ["  - Karte: Priorität=Bald; Rang=100; UE5=ja; GPU=hoch; nur ein Wort", "  - Grund: darum"]))
        self.b.put("F1", {"Frage": ""}, "a")
        self.assertNotIn("weitergeht", self.text())
        self.assertIn("Notiz mit Einzelheiten", self.text())

    def test_broken_list_is_only_read(self):
        p = self.root / "TASKS.md"
        p.write_text(self.text().replace("nur ein Beispiel\n```", "nur ein Beispiel"), encoding="utf-8", newline="\n")
        self.assertIn("Codeblock", self.b.faults(self.b.read())[0][1])
        with self.assertRaises(Refused):
            self.b.put("F1", {"Priorität": "Bald"}, "a")
        p.write_text(LIST + "- [ ] F1 Noch einmal\n", encoding="utf-8", newline="\n")
        with self.assertRaises(Refused):
            self.b.put("F1", {"Priorität": "Bald"}, "a")
        self.b.put("F2", {"Priorität": "Bald"}, "a")

    def test_what_a_box_means(self):
        (self.root / "board.json").write_text(json.dumps(SET | {"begun": "Prüfung offen"}), encoding="utf-8")
        self.b = Board(self.root)
        self.assertEqual(self.card("F2")["status"], "Prüfung offen")
        self.b.put("F2", {"Status": "In Arbeit"}, "a")
        self.assertEqual((self.card("F2")["status"], "Status=In Arbeit" in self.text()), ("In Arbeit", True))

    def test_wrong_values(self):
        for bad in ({"Priorität": "Dringend"}, {"Unsinn": "x"}, {"Kategorie": "a\n- [ ] F9 b"}, {"Kategorie": "a; Fest=ja"}, {"Braucht": "F77"}):
            with self.assertRaises(Refused):
                self.b.put("F1", bad, "a")
        self.b.put("F1", {"Braucht": "F2"}, "a")
        with self.assertRaises(Refused):
            self.b.put("F2", {"Braucht": "F1"}, "a")

    def test_places(self):
        for name in ("F2", "T001"):
            self.b.move(name, "Hoch", None, "Micha")
        order = lambda: [c["id"] for c in sorted(self.b.read(), key=lambda c: c["rank"]) if c["priority"] == "Hoch"]
        self.assertEqual(order(), ["F1", "F2", "T001"])
        # to the end of a column in which nobody has a place yet: one write, and the order of the others stays
        p = self.root / "TASKS.md"
        p.write_text(self.text().replace("## Neu", "".join(f"- [ ] T{n} Karte\n" for n in range(500, 540)) + "\n## Neu"), encoding="utf-8", newline="\n")
        had = len(self.b.history())
        self.b.move("F2", "Später", None, "Micha")
        late = [c["id"] for c in sorted(self.b.read(), key=lambda c: c["rank"]) if c["priority"] == "Später" and c["box"] != "x"]
        self.assertEqual((late[-1], [x for x in late if x.startswith("T5")], len(self.b.history())), ("F2", [f"T{n}" for n in range(500, 540)], had + 1))
        self.b.undo("Micha")
        for _ in range(12):  # often enough for the gaps to run out
            self.b.move("T001", "Hoch", "F1", "Micha")
            self.b.move("F2", "Hoch", "T001", "Micha")
            self.b.move("F1", "Hoch", "F2", "Micha")
            self.b.move("T001", "Hoch", "F2", "Micha")
            self.assertEqual(order(), ["F1", "T001", "F2"])

    def test_undo_leaves_later_changes_of_others(self):
        self.b.put("F1", {"Priorität": "Später"}, "Micha")
        self.b.put("F1", {"Status": "In Arbeit"}, "KI")
        self.b.undo("Micha")
        self.assertEqual((self.card("F1")["priority"], self.card("F1")["status"]), ("Hoch", "In Arbeit"))
        with self.assertRaises(Refused):
            self.b.undo("Micha")
        self.b.put("F2", {"Priorität": "Hoch"}, "Micha")
        self.b.put("F2", {"Priorität": "Später"}, "KI")
        with self.assertRaises(Clash):
            self.b.undo("Micha")
        self.assertEqual(self.card("F2")["priority"], "Später")

    def test_numbers_are_never_used_twice(self):
        self.b.number_all("a")
        self.assertEqual(self.card("T002")["text"], "Ohne Nummer")
        name = self.b.add("Neue Sache", "a", {"Priorität": "Hoch"})["id"]
        self.assertEqual((name, self.card(name)["section"], self.card(name)["priority"]), ("T003", "Neu eingegangen", "Hoch"))
        p = self.root / "TASKS.md"
        p.write_text("\n".join(l for l in self.text().split("\n") if "T003" not in l), encoding="utf-8", newline="\n")
        self.assertEqual(self.b.add("Noch eine", "a")["id"], "T004")
        self.assertIn("- [ ] kein Auftrag, nur ein Beispiel", self.text())

    def test_double_and_apart_again(self):
        self.b.merge("F1", "F2", "a")
        self.assertEqual((self.card("F1")["id"], self.card("F2")["priority"]), ("F2", "Hoch"))
        self.assertIn("Notiz mit Einzelheiten", self.text())
        self.b.split_off("F1", "a")
        self.assertEqual((self.card("F1")["id"], self.card("F1")["status"]), ("F1", "Offen"))

    def test_merge_and_who_waits_for_it(self):
        self.b.put("T001", {"Braucht": "F1"}, "a")
        before = self.text()
        self.b.merge("F1", "F2", "a")
        self.assertEqual(self.card("T001")["waits"], ["F2"])
        with self.assertRaises(Refused):
            self.b.reopen("F1", "", "a")
        self.b.undo("a")
        self.assertEqual((self.card("F1")["status"], self.card("F2")["priority"], self.card("T001")["waits"]), ("Offen", "Mittel", ["F1"]))
        self.assertEqual(self.text(), before)
        with self.assertRaises(Refused):
            self.b.merge("F1", "F3", "a")  # a new report does not vanish in a finished card
        with self.assertRaises(Refused):
            self.b.merge("F1", "T001", "a")  # it would wait for itself

    def test_archive_keeps_the_ties(self):
        self.b.put("T001", {"Braucht": "F2"}, "a")
        self.b.merge("F1", "F2", "a")
        self.b.put("F2", {"Status": "Erledigt"}, "a")
        self.b.put_away("F2", "a")
        self.assertEqual((self.card("T001")["waits"], [x for x in self.b.faults(self.b.read()) if x[0]]), ([], []))
        with self.assertRaisesRegex(Refused, "F2 liegt im Archiv"):
            self.card("F1")
        # another card of that number: both stay, the newer one comes back
        p = self.root / "TASKS.md"
        p.write_text(self.text() + "- [x] F2 Andere Fassung\n", encoding="utf-8", newline="\n")
        self.b.put_away("F2", "a")
        self.b.take_back("F2", "a")
        self.assertEqual((self.card("F2")["text"], [c["text"] for c in self.b.read(self.b.archive)]), ("Andere Fassung", ["Laufen"]))

    def test_archive_and_back(self):
        with self.assertRaises(Refused):
            self.b.put_away("F1", "a")
        self.b.put("F1", {"Status": "Erledigt", "Nachweis": "Lauf 7"}, "a")
        block = self.text().split("## 2.")[0]
        self.b.put_away("F1", "a")
        self.assertNotIn("Kamera springt", self.text())
        self.assertIn("zweiter Teil", (self.root / "archive.md").read_text(encoding="utf-8"))
        self.b.take_back("F1", "a")
        self.assertEqual(self.card("F1")["fields"]["Nachweis"], "Lauf 7")
        self.assertEqual(self.b.read(self.b.archive), [])
        self.assertTrue(all(l in self.text() for l in block.split("\n")))

    def test_comes_back(self):
        self.b.put("F1", {"Status": "Erledigt", "Nachweis": "Lauf 7"}, "a")
        self.b.reopen("F1", "springt wieder", "Micha")
        c = self.card("F1")
        self.assertEqual(c["status"], "Offen")
        self.assertIn("springt wieder (war erledigt mit: Lauf 7)", c["fields"]["Regression"])


class Choosing(Base):
    def first(self, **m):
        r = choose(self.b.read(), mode(**m))
        return r["first"] and r["first"]["id"]

    def test_the_owners_order_counts(self):
        self.assertEqual(self.first(), "F1")
        self.b.move("T001", "Hoch", "F1", "Micha")
        self.assertEqual(self.first(), "T001")
        self.b.put("F2", {"Fest": "ja"}, "Micha")
        self.assertEqual(self.first(), "F2")

    def test_without_the_editor(self):
        self.assertEqual(self.first(side=True), "T001")
        self.b.put("T001", {"UE5": ""}, "a")
        self.assertIsNone(self.first(side=True), "unknown need counts as need")

    def test_limits_hold_until_the_owner_lifts_them(self):
        s = Session(self.b)
        s.take("F1", "", "KI")
        s.write(mode=tighter(tighter(s.read()["mode"], no_ue=True), only="Figur"))
        self.assertEqual((s.read()["mode"]["no_ue"], s.read()["mode"]["only"]), (True, "Figur"))
        with self.assertRaises(Refused):
            s.take("F1", "", "KI")  # begun or not, it needs the editor

    def test_only_one_thing_and_what_it_needs(self):
        self.b.put("F1", {"Braucht": "T001"}, "a")
        self.assertEqual(self.first(only="Figur"), "T001")
        self.b.put("F1", {"Freigabe": "Micha"}, "a")
        self.assertEqual(self.first(only="Figur"), "F2")

    def test_the_board_shows_the_order_that_counts(self):
        self.b.put("F1", {"Status": "Erledigt"}, "a")
        self.b.put("T001", {"Priorität": "Mittel"}, "a")
        p = self.root / "TASKS.md"
        p.write_text(self.text().replace("- [~] F2", "- [ ] F4 Neu\n  - Karte: Priorität=Mittel\n- [~] F2"), encoding="utf-8", newline="\n")
        column = [c["id"] for c in sorted(self.b.read(), key=lambda c: c["rank"]) if c["priority"] == "Mittel"]
        self.assertEqual((column, self.first()), (["F2", "F4", "T001"], "F2"))

    def test_what_a_card_waits_for_comes_first(self):
        self.b.put("F1", {"Braucht": "T001"}, "a")
        r = choose(self.b.read(), mode())
        self.assertEqual((r["first"]["id"], r["why"]), ("T001", "Voraussetzung für F1 (Hoch)"))

    def test_owners_yes_blocked_put_back_and_time(self):
        for field in ({"Freigabe": "Micha"}, {"Zurück": "ja"}, {"Status": "Blockiert"}):
            self.b.put("F1", field, "a")
            self.assertEqual(self.first(), "F2")
            self.b.put("F1", {k: "Offen" if k == "Status" else "" for k in field}, "a")
        self.b.put("F1", {"Dauer": "lang"}, "a")
        soon = time.strftime("%H:%M", time.localtime(time.time() + 40 * 60))
        self.assertEqual(self.first(until=soon), "T001")
        self.assertEqual(self.first(only="Werkzeuge"), "T001")

    def test_twice_out_of_turn_is_enough(self):
        s = Session(self.b)
        with self.assertRaises(Refused):
            s.take("T001", "", "KI")
        self.b.put("F2", {"Status": "Blockiert"}, "KI")
        self.b.put("F2", {"Status": "Offen"}, "KI")
        for name in ("F2", "T001"):
            s.take(name, "gleicher Testlauf", "KI")
            self.b.put(name, {"Status": "Erledigt"}, "KI")
        self.b.add("Kleinkram", "KI")
        with self.assertRaises(Refused):
            s.add("Kleinkram", "KI", {"Fest": "ja"}, None)
        self.b.put("T001", {"Status": "In Arbeit"}, "KI")
        s.take("T001", "", "KI")
        with self.assertRaises(Refused):
            s.take("T002", "geht schnell", "KI")
        self.assertEqual(s.take("F1", "", "KI")["id"], "F1")
        self.assertEqual(self.card("F1")["priority"], "Hoch")
        self.assertTrue(s.read()["active"])


    def test_limits_only_get_narrower(self):
        m = tighter(mode(), until="22:00", only="Figur")
        early, late = m | {"until": "2099-01-01T10:00"}, "2099-01-01T12:00"
        with self.assertRaises(Refused):
            tighter(early, until=late)
        self.assertEqual(tighter(early, until="2099-01-01T09:00")["until"], "2099-01-01T09:00")
        self.assertEqual(tighter(tighter(early, until="offen"), until=late)["until"], late)
        self.assertEqual(tighter(m, only="F2")["only"], "Figur + F2")
        self.assertIsNone(choose(self.b.read(), tighter(mode(only="Werkzeuge"), only="F1"))["first"])

    def test_a_number_means_only_that_card(self):
        p = self.root / "TASKS.md"
        p.write_bytes(self.text().replace("- [ ] F1 Kamera", "- [ ] F10 Kamera").encode())
        self.assertIsNone(choose(self.b.read(), mode(only="F1"))["first"])

    def test_light_starts_the_editor_only_for_short_work(self):
        self.assertEqual(self.first(light=True), "T001")
        self.b.put("F1", {"Dauer": "kurz"}, "a")
        self.assertEqual(self.first(light=True), "F1")


class SecondReview(Base):
    def test_archive_keeps_an_older_card_of_the_same_number(self):
        self.b.put_away("F3", "a")
        with open(self.root / "archive.md", "a", encoding="utf-8", newline="\n") as f:
            f.write("- [x] F3 Eine neuere mit derselben Nummer\n")
        self.b.take_back("F3", "a")
        before = (self.root / "archive.md").read_bytes()
        with self.assertRaises(Refused):
            self.b.take_back("F3", "a")
        self.assertEqual((self.root / "archive.md").read_bytes(), before)
        self.assertIn("Schon fertig", before.decode())

    def test_back_from_the_archive_without_the_section(self):
        p = self.root / "TASKS.md"
        p.write_bytes(self.text().replace("## Neu eingegangen\n", "").encode())
        self.b.put_away("F3", "a")
        self.b.take_back("F3", "a")
        self.assertEqual((self.card("F3")["priority"], self.card("F3")["category"]), ("Später", "Figur"))

    def test_undo_of_a_move_takes_back_every_place(self):
        self.b.put("F2", {"Priorität": "Später"}, "a")
        before = self.text()
        self.b.move("F2", "Später", None, "a")
        self.assertNotEqual(self.text(), before)
        self.b.undo("a")
        self.assertEqual(self.text(), before)

    def test_merged_and_vanished_cards_are_not_moved_blindly(self):
        self.b.merge("F2", "F1", "a")
        before = self.text()
        for work in (lambda: self.b.move("F2", "Später", None, "a"), lambda: self.b.put("F2", {"GPU": "keine"}, "a")):
            with self.assertRaises(Refused):
                work()
        with self.assertRaises(Clash):
            self.b.move("T001", "Hoch", "F3", "a")
        self.assertEqual(self.text(), before)

    def test_merge_carries_the_owners_yes(self):
        self.b.put("F2", {"Freigabe": "Micha"}, "a")
        before = self.text()
        self.b.merge("F2", "F1", "a")
        self.assertEqual(self.card("F1")["fields"]["Freigabe"], "Micha")
        self.b.split_off("F2", "a")
        self.assertEqual(self.text(), before)

    def test_a_merged_card_does_not_move_the_other_one(self):
        self.b.merge("F2", "F1", "a")
        before = self.text()
        with self.assertRaises(Refused):
            self.b.merge("F2", "T001", "a")
        self.assertEqual(self.text(), before)

    def test_text_keeps_bold_and_both_versions(self):
        p = self.root / "TASKS.md"
        p.write_bytes(self.text().replace("- [ ] F1 Kamera springt: beim Hocken", "- [ ] F1 **Kamera springt:** beim Hocken ").encode())
        c = self.card("F1")
        self.b.text("F1", c["text"].replace("Hocken", "Liegen"), c["text"], "a")
        self.assertIn("- [ ] F1 **Kamera springt:** beim Liegen", self.text())
        with self.assertRaises(Clash):
            self.b.text("F1", "Meins", c["text"], "Micha")
        e = self.b.history()[-1]
        self.assertEqual((e["wanted"], "Liegen" in e["now"]), ("Meins", True))
        self.b.text("F1", "Schlicht", self.card("F1")["text"], "a")
        self.assertIn("- [ ] F1 Schlicht\n", self.text())

    def test_what_a_blocked_card_waits_for_comes_first(self):
        self.b.put("F1", {"Status": "Blockiert", "Grund": "fehlt", "Braucht": "T001"}, "a")
        self.assertEqual(choose(self.b.read(), mode())["first"]["id"], "T001")

    def test_an_open_box_on_no_card_is_named(self):
        p = self.root / "TASKS.md"
        p.write_bytes(self.text().replace("Ende\n", "- Ein Punkt\n  - [ ] vergessener Teil\n").encode())
        self.assertTrue(any("vergessener Teil" in t for _, t in self.b.faults(self.b.read())))

    def test_undo_gets_past_what_cannot_be_undone(self):
        self.b.put("F2", {"GPU": "keine"}, "a")
        self.b.put("F1", {"GPU": "keine"}, "a")
        self.b.put("F1", {"GPU": "mittel"}, "b")
        with self.assertRaises(Refused):
            self.b.undo("a")
        self.b.undo("a")
        self.assertNotIn("GPU", self.card("F2")["fields"])

    def test_fixed_cards_have_their_own_order(self):
        for n, r in (("F1", "100"), ("F2", "200")):
            self.b.put(n, {"Fest": "ja", "Rang": r, "Priorität": "Hoch"}, "Micha")
        self.b.move("F2", "Hoch", "F1", "Micha")
        self.assertEqual(choose(self.b.read(), mode())["first"]["id"], "F2")
        self.b.move("F2", "Hoch", None, "Micha")
        self.assertEqual(choose(self.b.read(), mode())["first"]["id"], "F1")

    def test_parts_of_a_merged_card_are_ticked_there(self):
        self.b.add("Teil eins", "a", parent="F1")
        self.b.merge("F1", "F2", "a")
        self.b.tick("F1", "Teil eins", True, "a")
        self.assertIn("- [x] Teil eins", self.text())

    def test_a_loose_open_point_is_named(self):
        p = self.root / "TASKS.md"
        p.write_bytes(self.text().replace("Ende\n", "- Offen: vergessener Punkt\n- Erledigt: anderes\n").encode())
        said = [t for _, t in self.b.faults(self.b.read())]
        self.assertTrue(any("vergessener Punkt" in t for t in said))
        self.assertFalse(any("anderes" in t for t in said))

    def test_an_open_question_comes_along(self):
        self.b.put("F1", {"Frage": "Rot oder blau?"}, "a")
        self.b.merge("F1", "F2", "a")
        self.assertEqual(self.card("F2")["fields"]["Frage"], "Rot oder blau?")
        self.b.split_off("F1", "a")
        self.assertNotIn("Frage", self.card("F2")["fields"])

    def test_every_regression_stays(self):
        for n in ("eins", "zwei"):
            self.b.put("F1", {"Status": "Erledigt", "Nachweis": "Lauf " + n}, "a")
            self.b.reopen("F1", "Grund " + n, "a")
        for w in ("Grund eins", "Lauf eins", "Grund zwei", "Lauf zwei"):
            self.assertIn(w, self.card("F1")["fields"]["Regression"])


class Parts(Base):
    def setUp(self):
        super().setUp()
        self.b.add("Teil eins", "a", {"Gehört zu": "F1", "Priorität": "Mittel"})
        self.b.add("Teil zwei", "a", {"Gehört zu": "F1", "Priorität": "Später", "Prüfstufe": "Kern"})
        self.one, self.two = (p["id"] for p in self.card("F1")["parts"])

    def test_the_big_card_knows_its_parts_across_columns(self):
        self.assertEqual([(p["title"], p["priority"]) for p in self.card("F1")["parts"]], [("Teil eins", "Mittel"), ("Teil zwei", "Später")])
        self.assertEqual((self.card(self.one)["parent"], tally(self.card("F1"))), ("F1", "0 von 2 fertig"))

    def test_next_names_only_parts(self):
        self.b.put("F2", {"Status": "Erledigt"}, "a")
        self.assertEqual(choose(self.b.read(), mode())["first"]["id"], self.one)
        for p in (self.one, self.two):
            self.b.put(p, {"Status": "Erledigt"}, "a")
        self.assertNotEqual(choose(self.b.read(), mode())["first"]["id"], "F1")
        with self.assertRaisesRegex(Refused, "große Karte"):
            Session(self.b).take("F1", "x", "a")

    def test_the_big_card_ends_after_its_parts(self):
        with self.assertRaisesRegex(Refused, self.two):
            self.b.put("F1", {"Status": "Erledigt"}, "a")
        for p in (self.one, self.two):
            self.b.put(p, {"Status": "Erledigt"}, "a")
        self.b.put_away(self.one, "a")  # one in the archive still counts
        self.assertEqual(tally(self.card("F1")), "2 von 2 fertig")
        self.b.put("F1", {"Status": "Erledigt"}, "a")
        self.b.reopen(self.two, "wieder da", "a")
        self.assertEqual(self.card("F1")["status"], "Offen")

    def test_one_level_and_no_circle(self):
        with self.assertRaisesRegex(Refused, "eine Ebene"):
            self.b.add("Enkel", "a", {"Gehört zu": self.one})
        with self.assertRaisesRegex(Refused, "eine Ebene"):
            self.b.put("F1", {"Gehört zu": "F2"}, "a")
        with self.assertRaises(Refused):
            self.b.put("F2", {"Gehört zu": "F2"}, "a")
        with self.assertRaises(Refused):
            self.b.put("F2", {"Gehört zu": "F99"}, "a")
        with self.assertRaisesRegex(Refused, "Kreis"):
            self.b.put(self.one, {"Braucht": "F1"}, "a")
        with self.assertRaisesRegex(Refused, "Unterkarten"):
            self.b.merge("F1", "F2", "a")
        self.b.put(self.two, {"Braucht": self.one}, "a")
        self.assertEqual(self.b.faults(self.b.read())[1:], [])

    def test_what_holds_for_the_big_card_holds_for_its_parts(self):
        self.b.put("F1", {"Braucht": "T001"}, "a")
        self.assertEqual(self.card(self.one)["waits"], ["T001"])
        self.b.put("F1", {"Braucht": "", "Freigabe": "Micha"}, "a")
        cards = self.b.read()
        self.assertIn("Ja von Micha", hindrance(self.card(self.one), mode(), {c["id"]: c for c in cards}))

    def test_waiting_for_a_big_card_pulls_its_parts(self):
        self.b.put("F2", {"Braucht": "F1", "Priorität": "Hoch"}, "a")
        self.assertEqual(choose(self.b.read(), mode())["first"]["id"], self.one)

    def test_a_merged_part_counts_as_the_other(self):
        self.b.merge(self.one, self.two, "a")
        self.assertEqual([p["id"] for p in self.card("F1")["parts"]], [self.two])
        self.b.merge(self.two, "F1", "a")
        self.assertEqual(self.card("F1")["parts"], [])

    def test_never_more_begun_than_allowed(self):
        self.b.set["max_begun"] = 1
        self.b.put("F2", {"Status": "In Arbeit"}, "a")
        with self.assertRaisesRegex(Refused, "schon 1 Karten"):
            Session(self.b).take(self.one, "x", "a")
        Session(self.b).take("F2", "x", "a")


class Areas(Base):
    def setUp(self):
        super().setUp()
        self.b.set["areas"] = {"Figur": dict(short="FIG", label="Figur", symbol="x", color="1 2% 3%"), "Möbel": dict(short="OBJ", label="Möbel", symbol="y", color="1 2% 3%")}
        (self.root / "board.json").write_text(json.dumps(self.b.set), encoding="utf-8")
        self.b = Board(self.root)

    def new(self, **v):
        return self.b.add("Neu", "a", {k.replace("_", " "): x for k, x in v.items()})["id"]

    def test_the_short_of_the_area_and_one_counter(self):
        self.assertEqual([self.new(Kategorie="Möbel"), self.new(Kategorie="Figur")], ["OBJ-2", "FIG-3"])
        self.b.put("OBJ-2", {"Kategorie": "Figur"}, "a")
        self.assertEqual((self.card("OBJ-2")["category"], self.card("F1")["area"], self.b.faults(self.b.read())[1:]), ("Figur", "FIG", []))

    def test_parts_carry_the_number_of_the_big_card(self):
        big = self.new(Kategorie="Möbel")
        self.assertEqual([self.new(Gehört_zu=big), self.new(Gehört_zu=big), self.new(Gehört_zu="F1")], [big + ".1", big + ".2", "F1.1"])
        self.assertEqual((self.card("F1.1")["category"], self.card(big + ".2")["parent"]), ("Figur", big))
        self.b.put(big + ".2", {"Status": "Erledigt"}, "a")
        self.b.put_away(big + ".2", "a")
        self.assertEqual(self.new(Gehört_zu=big), big + ".3")

    def test_no_card_without_an_area(self):
        for v in ({}, {"Kategorie": "Gibt es nicht"}):
            with self.assertRaisesRegex(Refused, "Figur | Möbel"):
                self.new(**v)

    def test_only_by_short_and_by_number(self):
        big = self.new(Kategorie="Möbel")
        part = self.new(Gehört_zu=big)
        said = lambda only: [c["id"] for c in self.b.read() if belongs(c, only)]
        self.assertEqual((said("obj"), said(big), said(part), said("Möb")), ([big, part], [big, part], [part], [big, part]))


class Commands(Base):
    def call(self, *a):
        return subprocess.run([sys.executable, str(ROOT / "board.py"), "--project", str(self.root), *a], capture_output=True, text=True, encoding="utf-8")

    def test_from_the_shell(self):
        self.assertIn("Dran: F1", self.call("next").stdout)
        self.assertEqual(self.call("take", "F1").returncode, 0)
        self.assertIn("Angefangen: F1", self.call("next").stdout)
        self.assertIn("offene Teilaufgaben", self.call("done", "F1", "--proof", "x").stderr)
        self.b.tick("F1", "F1a erster Teil", True, "a")
        self.assertIn("keine Abnahme", self.call("done", "F1", "--proof", "Lauf 3").stderr)
        self.call("set", "F1", "Abnahme=Kamera bleibt ruhig")
        self.assertEqual(self.call("done", "F1", "--proof", "Lauf 3").returncode, 0)
        self.assertIn("F1 | Nachweis: Lauf 3", self.call("handover").stdout)
        self.assertIn("Ohne Nummer", self.call("check").stdout)
        self.assertNotEqual(self.call("set", "F2", "Status=Erledigt").returncode, 0)
        self.assertIn("F3", self.call("list", "--all", "--find", "fertig").stdout)
        self.assertEqual(self.call("archive", "F3").returncode, 0)
        self.assertIn("im Archiv", self.call("list", "--all", "--find", "fertig").stdout)
        self.assertEqual(self.call("unarchive", "F3").returncode + self.call("show", "F3").returncode + self.call("text", "F3", "Neuer Text").returncode + self.call("tick", "F1", "F1a", "--open").returncode, 0)
        self.assertEqual(self.call("number").returncode + self.call("check").returncode, 0)


    def test_the_owners_value_is_not_overwritten(self):
        self.assertIn("noch nicht angesehen", self.call("set", "F1", "GPU=keine").stderr)
        self.call("show", "F1")
        self.b.put("F1", {"GPU": "mittel"}, "Micha")
        self.assertIn("steht inzwischen auf", self.call("set", "F1", "GPU=keine").stderr)
        self.assertEqual((self.card("F1")["fields"]["GPU"], self.b.history()[-1]["kind"]), ("mittel", "clash"))
        self.assertEqual(self.call("set", "F1", "Tokens=hoch").returncode, 0)

    def test_the_owners_yes_and_order_are_not_taken(self):
        self.b.put("F1", {"Freigabe": "Micha"}, "Micha")
        self.call("show", "F1")
        for value in ("Freigabe=", "Priorität=Später", "Rang=5", "Fest=ja", "Zurück=ja"):
            self.assertIn("gehört Micha", self.call("set", "F1", value).stderr)
        self.assertIn("take F1", self.call("set", "F1", "Status=In Arbeit").stderr)
        self.b.tick("F1", "F1a erster Teil", True, "a")
        self.assertIn("das Ja von Micha", self.call("done", "F1", "--proof", "x").stderr)
        self.assertEqual(self.call("set", "F1", "Freigabe=", "--why", "Micha: ja, mach").returncode, 0)

    def test_text_the_owner_changed_stays(self):
        self.assertIn("noch nicht angesehen", self.call("text", "F1", "Neu").stderr)
        self.call("show", "F1")
        self.b.text("F1", "Von Micha", self.card("F1")["text"], "Micha")
        self.assertIn("inzwischen geändert", self.call("text", "F1", "Neu").stderr)
        self.assertEqual(self.card("F1")["text"], "Von Micha")

    def test_begun_work_nobody_does_is_named(self):
        self.b.put("F2", {"Status": "In Arbeit"}, "KI")
        self.assertIn("Liegt angefangen da: F2", self.call("next").stdout)

    def test_mode_from_the_shell(self):
        self.call("mode", "--no-ue")
        self.assertIn("ohne UE5", self.call("mode").stdout)
        self.assertIn("nur Figur, ", self.call("mode", "--only", "Figur").stdout.replace("ohne UE5, nur Figur", "nur Figur, "))
        self.assertIn("frei", self.call("mode", "--free").stdout)


class Browser(Base):
    def setUp(self):
        super().setUp()
        got = threading.Event()
        self.server = None

        def ready(server):
            self.server = server
            got.set()
        self.thread = threading.Thread(target=serve, args=(self.root, False, ready), daemon=True)
        self.thread.start()
        self.assertTrue(got.wait(5))
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.key = self.get("/").split('board-key" content="')[1].split('"')[0]

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(5)
        super().tearDown()

    def get(self, path, **head):
        with urllib.request.urlopen(urllib.request.Request(self.url + path, headers=head)) as r:
            return r.read().decode("utf-8")

    def post(self, body, path="/api/do", **head):
        head = {"Origin": self.url, "X-Board": self.key} | head
        try:
            with urllib.request.urlopen(urllib.request.Request(self.url + path, json.dumps(body).encode(), {k: v for k, v in head.items() if v})) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            with e:
                return e.code, json.loads(e.read())

    def test_drag_is_in_the_list_and_guides_the_choice(self):
        code, state = self.post(dict(do="move", id="T001", priority="Hoch", before="F1", expect={"Priorität": "Später"}))
        self.assertEqual((code, state["next"]["id"]), (200, "T001"))
        self.assertEqual(self.card("T001")["priority"], "Hoch")

    def test_change_of_the_command_line_is_seen(self):
        self.b.put("F1", {"Status": "In Arbeit"}, "KI")
        self.assertEqual(json.loads(self.get("/api/state"))["cards"][0]["status"], "In Arbeit")

    def test_foreign_pages_cannot_write(self):
        move, before = dict(do="move", id="F1", priority="Später"), self.text()
        for head in ({"Origin": "http://evil.example"}, {"Origin": ""}, {"X-Board": "falsch"}, {"Host": "evil.example"}):
            self.assertEqual(self.post(move, **head)[0], 403)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get("/../board.json")
        e.exception.close()
        self.assertEqual(self.text(), before)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_clash_and_nonsense(self):
        self.assertEqual(self.post(dict(do="set", id="F1", values={"Priorität": "Bald"}, expect={"Priorität": "Später"}))[0], 409)
        self.assertEqual(self.post(dict(do="set", id="F1"))[0], 400)
        self.assertEqual(self.post(dict(do="format c"))[0], 400)

    def test_second_start_finds_the_first(self):
        t = time.time()
        serve(self.root, False)  # comes back at once instead of serving a second time
        self.assertLess(time.time() - t, 5)


class Feedback(Base):
    NOTE = "{}\n\nOrt: V(X=1.00, Y=2.00)  Blick: 26°  Uhrzeit: 7.7  Karte: Welt\nVersion: abc vom 25.12. 02:28  FPS: 40\nGrafik: Gesamtstufe Mittel\n"

    def setUp(self):
        super().setUp()
        (self.root / "Notizen").mkdir()
        for name, text in (("2026-12-25_20-09-25", "Die Kamera springt beim Hocken schon wieder"), ("2026-12-25_20-10-18", "Zweite Notiz: mit Doppelpunkt")):
            (self.root / "Notizen" / f"{name}.txt").write_text(self.NOTE.format(text), encoding="utf-8-sig")
        self.b.set["feedback"] = {"folder": "Notizen"}

    def told(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            feedback.show(self.b, self.b.read(), False)
        return out.getvalue()

    def test_new_ones_without_the_graphics(self):
        told = self.told()
        for part in ("Die Kamera springt", "Zweite Notiz: mit Doppelpunkt", "Uhrzeit: 7.7", "Version: abc vom 25.12. 02:28  FPS: 40", "passt vielleicht: F1", "2 neu"):
            self.assertIn(part, told)
        self.assertNotIn("Gesamtstufe", told)

    def test_a_card_remembers_it_and_a_done_one_lets_it_go(self):
        self.b.put("F1", {"Rückmeldung": "25_20-09-25"}, "a")
        told = self.told()
        self.assertIn("1 neu, 1 schon eingetragen", told)
        self.assertNotIn("gelöscht werden", told)
        self.b.merge("F1", "T001", "a")
        self.assertNotIn("gelöscht werden", self.told(), "the card it went into is still open")
        self.b.put("T001", {"Status": "Erledigt"}, "a")
        self.assertIn("2026-12-25_20-09-25.txt  (T001)", self.told())
        self.assertEqual(len(list((self.root / "Notizen").iterdir())), 2, "nothing is deleted")

    def test_another_day_at_the_same_time_is_another_note(self):
        self.b.put("F1", {"Rückmeldung": "24_20-09-25"}, "a")
        self.assertIn("2 neu", self.told())

    def test_pictures_fit_on_two_sheets(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow")
        for i in range(20):
            Image.new("RGB", (64, 36)).save(self.root / "Notizen" / f"2026-12-26_10-10-{i:02}.png")
            (self.root / "Notizen" / f"2026-12-26_10-10-{i:02}.txt").write_text("x", encoding="utf-8")
        self.assertEqual(len(feedback.sheets(self.b, feedback.notes(self.b))), 2)


if __name__ == "__main__":
    unittest.main()
