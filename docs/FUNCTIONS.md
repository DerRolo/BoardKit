# Was BoardKit kann

## Board
- **Ansicht Priorität:** vier Spalten Hoch, Mittel, Bald, Später. Karten mit der Maus zwischen den Spalten und innerhalb verschieben, oder über das Menü „⋯“ auf der Karte (auch mit der Tastatur).
- **Ansicht Status:** Offen, In Arbeit, Prüfung offen, Blockiert, Erledigt (eingeklappt). Ein neuer Status ändert die Priorität nicht.
- **Karte anklicken:** Text, Felder, Teilaufgaben, Notizen, Verlauf, Zusammenführen mit einer anderen, wieder öffnen, ins Archiv.
- **Große Karten und Unterkarten:** Unterkarten sind normale Karten mit eigener Spalte, Priorität, Status und Prüfstufe. Sie nennen oben ihre große Karte, die große listet alle mit Stand („3 von 7 fertig“). Beim Überfahren leuchten alle zusammengehörigen auf, ein Klick auf den Namen öffnet die Karte.
- **Suche und Filter:** Wörter, Kategorie, Priorität, Status, Ohne UE5, Ohne GPU-Last, Nebenarbeiten, Blockiert, Prüfung offen. Alles kombinierbar, Wörter und Auswahl gelten auch im Archiv.
- **Neue Aufgabe:** zeigt beim Schreiben ähnliche Karten, damit nichts doppelt entsteht.
- **Rückgängig:** nimmt die letzte eigene Änderung zurück. Hat inzwischen jemand anderes denselben Wert geändert, bleibt dessen Wert stehen, und das Board sagt es.
- **Fragen an mich, Hinweise, Archiv, Verlauf:** eigene ruhige Ansichten, nichts drängt sich auf.
- Oben rechts steht nach jeder Änderung, ob sie gespeichert ist.

## Karte in der Liste
```markdown
- [ ] F9 Kurzer Titel: Beschreibung
  - Karte: Priorität=Hoch; Rang=200; UE5=ja; GPU=mittel; Braucht=F13
  - Abnahme: Woran man sieht, dass es fertig ist
  - [ ] Teilaufgabe
  - freie Notiz
```
- Kästchen: `[ ]` offen, `[x]` erledigt, `[~]` ohne weitere Angabe das, was `begun` in `board.json` sagt (sonst „In Arbeit“). Jeder andere Status steht zusätzlich als `Status=`.
- Kurze Felder in der Zeile „Karte“: Priorität, Rang, Status, Kategorie, UE5 (ja, nein), GPU (keine, mittel, hoch), Tokens (niedrig, mittel, hoch), Dauer (kurz, mittel, lang), Braucht (Nummern), Fest (ja: vor allem anderen), Zurück (ja: zurückgestellt), Freigabe (Name aus `owner` in `board.json`: erst nach dessen Ja), Siehe (zusammengeführt mit), CPU (gering, hoch), Programme (außer UE5), Prüfstufe (schnell, sichtbar, Kern), Gehört zu (Nummer der großen Karte), Unterbrechbar (ja, nein), Tags.
- Lange Felder in eigener Zeile: Abnahme, Prüfungen (welche nötig sind), Nächster Schritt, Grund, Nachweis, Frage, Regression.
- Fehlen Priorität oder Kategorie, gilt, was `board.json` für den Abschnitt festlegt.
- Neue Nummern bestehen aus dem Kürzel des Bereichs und einer Zahl, die über alle Bereiche weiterläuft (`OBJ-414`). Unterkarten heißen wie ihre große Karte mit Punkt (`OBJ-414.1`). Der Zähler steht am Ende der Liste, eine Nummer wird nie zweimal vergeben und ändert sich nie. Ohne `areas` in `board.json` beginnen neue Nummern mit T.
- `areas` in `board.json`: Kategorie, dazu `short` (Kürzel), `label` (Name im Board), `symbol`, `color` (Farbton, Sättigung, Helligkeit). Eine neue Karte braucht eine dieser Kategorien, eine Unterkarte übernimmt sie.

## Auswahlregel
1. Was mit `Fest=ja` markiert ist, dann die Priorität, dann der Platz in der Spalte. Karten ohne eigenen Platz stehen dahinter, Angefangenes vor Neuem. Das Board zeigt genau diese Reihenfolge.
2. Übergangen wird, was blockiert, zurückgestellt oder noch nicht freigegeben ist, auf etwas wartet oder nicht zum Modus passt, auch wenn die Karte schon begonnen ist. Der Grund steht dabei.
3. Wartet eine Karte auf eine andere, kommt diese zuerst dran, egal wie niedrig sie steht und auch wenn der Modus auf etwas anderes begrenzt ist. Eine zusammengeführte Karte zählt als die, in die sie aufging; Archiviertes zählt als erledigt.
4. Große Karten werden nie genannt, nur ihre Unterkarten. Was die große braucht oder was sie aufhält (Freigabe, zurückgestellt), gilt auch für diese.
5. Unbekannter Bedarf zählt als Bedarf: Ohne Angabe startet im Modus „ohne UE5“ nichts, das den Editor brauchen könnte.
6. Vorziehen geht nur mit genanntem Grund. Nach zwei Vorziehungen hintereinander muss die Karte an die Reihe, die eigentlich dran ist.

## Befehle (für die KI, das Board muss nicht laufen)
`python -X utf8 <Pfad zu BoardKit>/board.py <Befehl>` im Projektordner

| Befehl | Wirkung |
|---|---|
| `next`, `next --passed` | was dran ist, warum, was dazu passt, was übergangen wurde |
| `take F9 [--why "Grund"]` | Karte beginnen, mit Grund auch außer der Reihe |
| `set F9 Status="Prüfung offen" GPU=mittel` | Felder setzen, leerer Wert nimmt weg. Priorität, Rang, Fest, Zurück und Freigabe nur mit `--why "Wort des Besitzers"`. Beginnen geht nur mit `take` |
| `done F9 --proof "Lauf stances, 0 Fehler"` | erledigt, nur mit Nachweis und Abnahme, ohne offene Teilaufgaben und offene Freigabe |
| `reopen F9 --why "..."` | wieder aufgetreten, der alte Nachweis bleibt dabei |
| `add "Text" Kategorie=Audio Priorität=Hoch`, `add "Text" "Gehört zu=F9"`, `add "Teil" --parent F9` | neue Karte, neue Unterkarte, neue Teilaufgabe (Kästchen in der Karte) |
| `note`, `merge A B`, `unmerge A`, `undo` | Notiz, zusammenführen, trennen, eigene Änderung zurück |
| `list`, `list --all --find Axt`, `show F9`, `check` | suchen (mit `--all` auch Erledigtes und das Archiv), ansehen, Liste auf Fehler prüfen |
| `tick F9 F9a`, `text F9 "Neu"`, `archive F9`, `unarchive F9` | Teilaufgabe abhaken (`--open` macht sie wieder offen), Text ändern, ins Archiv und zurück |
| `mode --side`, `--no-ue`, `--no-gpu`, `--light`, `--only Map`, `--until 23:30` | Grenzen kommen zu den bestehenden dazu und werden nur enger. `--only` meint mit einer Nummer genau diese Karte, sonst die Kategorie. `--light` lässt UE5 nur für Karten mit `Dauer=kurz` zu. `mode` allein zeigt sie nur. `--until offen` nimmt die Endzeit weg, `--free` hebt alles auf |
| `feedback [--no-pictures]` | neue Rückmeldungen aus dem Spiel mit Text, Ort, Uhrzeit, Version und FPS, passende Karten als Vorschlag, die Bilder auf ein bis zwei Übersichten in `.board/`, dazu was nach dem Erledigen gelöscht werden könnte. Es löscht und sortiert nichts. Eingetragen ist eine Rückmeldung, wenn eine Karte sie nennt: `set F9 Rückmeldung="25_20-09-25"` |
| `handover`, `pause` | Übergabe über die letzten 24 Stunden, Pause |
| `guide` | Anleitung für eine neue KI: erst wissen, was los ist, dann arbeiten, dann übergeben |
| `init <Ordner> [--owner Alex] [--name X] [--port N]` | Projekt einrichten oder anschließen, überschreibt nichts |

## Sicherheit der Liste
- Geändert werden nur die Zeilen der betroffenen Karte. Kommentare, Tabellen, Links, unbekannte Felder, Umlaute und Zeilenenden bleiben.
- Geschrieben wird in eine neue Datei, die dann als Ganzes die alte ersetzt. Ein Abbruch lässt den alten Stand stehen.
- Board und KI schreiben nacheinander. Ändern beide dieselbe Karte an verschiedenen Stellen, bleibt beides. Ändern beide denselben Wert, wird die zweite Änderung abgelehnt und beide Werte stehen im Verlauf. Dafür merkt sich die Befehlszeile, welchen Stand die KI zuletzt gesehen hat; eine nie angesehene Karte ändert sie nicht.
- Fehlt das Ende eines Codeblocks, wird die ganze Liste nur gelesen. Steht eine Nummer doppelt da, bleiben diese beiden Karten unverändert. „Hinweise“ nennt die Stelle.
- Der Dienst ist nur auf diesem Rechner erreichbar, nimmt Änderungen nur von der eigenen Seite an und schreibt nur die Liste und das Archiv.
