# Abnahmetests

Aus dem Auftrag vom 25.12.2026, Abschnitt 12. Stand 25.12.2026, Version 0.2.0. „Test“ ist ein Name in `tests/test_board.py`, „Browser“ eine Bedienung mit echter Maus in Edge an einer Kopie der Liste von DecaZ.

| Fall | Ergebnis | Nachweis |
|---|---|---|
| Start per Doppelklick, Pfad mit Leerzeichen und Umlaut, zweiter Start | bestanden | Browser: `Board.bat` aus `bk ä/Mein Spiel`, der zweite Start meldet „läuft schon“ |
| Karte ziehen, neu starten | bestanden | Browser: Priorität und Platz stehen danach in der Datei, das Board liest beim Start nur sie |
| Board zu, KI ändert Status | bestanden | `test_change_of_the_command_line_is_seen` |
| Änderung im Texteditor | bestanden | `test_edit_in_a_text_editor_is_kept`, `test_only_the_lines_of_the_card_change` |
| Priorität und Status gleichzeitig, Konflikt im selben Feld | bestanden | `test_two_writers`, `test_the_owners_value_is_not_overwritten` (Board gegen Befehlszeile), `test_many_writers_at_once`, `test_change_from_outside_in_the_same_moment` |
| Schreiben bricht ab, Datei ungültig | bestanden | `test_abort_while_writing`, `test_unreadable_list_is_not_overwritten`, `test_broken_list_is_only_read` |
| Mittlere Aufgabe passt zum laufenden Test | bestanden | `test_twice_out_of_turn_is_enough`: mit Grund erlaubt, Rangfolge bleibt |
| Ständig kommen kleine Aufgaben hinzu | bestanden | `test_twice_out_of_turn_is_enough` |
| Direkter Auftrag zum Kartenumbau | nicht geprüft | Regel in `CLAUDE.md`, zeigt sich erst beim nächsten solchen Auftrag |
| Nebenarbeiten ohne GPU | bestanden | `test_without_the_editor`, `test_limits_hold_until_the_owner_lifts_them` |
| Umsetzung fertig, Test untersagt | teilweise | Status „Prüfung offen“ und die Wiederaufnahme sind getestet, die Anwendung ist eine Regel in `CLAUDE.md` |
| Zeitgrenze naht, Kontingent nicht messbar | bestanden | `test_owners_yes_blocked_put_back_and_time`, Anzeige „nicht messbar“ |
| Zwei ähnliche Fehler, verschiedene Ziele | teilweise | Zusammenführen und Trennen lassen jeden Text stehen (`test_double_and_apart_again`, `test_merge_and_who_waits_for_it`). Dass man sie gar nicht erst zusammenführt, entscheidet, wer es tut |
| Erledigt, später wieder fehlerhaft | bestanden | `test_comes_back` |
| Sitzung unterbrochen | teilweise | `next` nennt das Angefangene (`test_from_the_shell`). Mit einer wirklich abgebrochenen KI-Sitzung noch nicht erlebt |

**Übernahme der Liste von DecaZ (25.12.):** 298 Karten vorher und nachher. Vergleich Zeile für Zeile: Neu waren nur die Nummern und der Zähler am Ende. Danach wurden Prioritäten, Bedarf und Fragen eingetragen.
