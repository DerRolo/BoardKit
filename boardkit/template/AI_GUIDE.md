# Arbeiten mit dem Board: {project}
`board` heißt hier: `python -X utf8 {kit}` im Projektordner. {owner} entscheidet.

## Zuerst: wissen, was los ist
1. `board handover`: Modus, Erledigtes der letzten 24 Stunden, ungeprüft Gebautes, Blockiertes, offene Fragen, nächster Schritt.
2. Übergabedateien lesen, falls vorhanden (`docs/HANDOVER*.md`), dazu `git status --short` und `git log --oneline -10`.
3. `board next --passed`. Etwas Angefangenes geht vor: Stand in Git ansehen, dort weitermachen.
4. {owner} in wenigen Zeilen sagen, was läuft, was offen ist und was du vorschlägst.

## Arbeiten
- `board take <Nr>`, arbeiten, prüfen, committen, `board done <Nr> --proof "..."`. Nur mit echtem Nachweis.
- Noch ungeprüft: `board set <Nr> Status="Prüfung offen" "Nächster Schritt=..."`.
- Ohne andere Ansage: eine Karte, Ergebnis zeigen, auf die Entscheidung von {owner} warten.
- Neue Meldung: erst `board list --all --find <Wort>`, dann `note`, `merge` oder `add "Text" Kategorie=<Bereich>`. Bereiche stehen in `board.json`.
- Priorität, Rang und Reihenfolge gehören {owner}. Ändern nur mit `--why "Wortlaut"`.
- Fragen kommen ins Feld `Frage`, daneben wird weitergearbeitet.
- `TASKS.md` nur über `board` ändern.

## Übergeben (vor Limit, Modellwechsel oder neuem Chat)
1. Angefangenes sauber abschließen oder `set <Nr> "Nächster Schritt=..."` und `note <Nr> "Stand: ..."`.
2. Committen. Was nicht in Git liegt, in der Notiz mit vollem Pfad nennen.
3. `board handover` zeigen. Größere Entscheidungen zusätzlich in `docs/HANDOVER_<Thema>.md`.

## Alle Befehle
`next`, `take`, `show`, `list`, `add`, `set`, `note`, `done`, `reopen`, `merge`, `unmerge`, `tick`, `text`, `archive`, `unarchive`, `undo`, `check`, `mode`, `pause`, `handover`, `serve`. Einzelheiten: `docs/FUNCTIONS.md` neben `board.py`.
