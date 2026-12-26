# BoardKit

Ein Aufgabenboard für den eigenen Rechner. Die Markdown-Liste des Projekts bleibt die einzige Quelle. Board und Entwicklungs-KI benutzen dieselbe Liste und dieselbe Auswahlregel.

- **Starten:** im Projekt `Board.bat` doppelklicken. Ein zweiter Doppelklick öffnet dasselbe Board.
- **Beenden:** Knopf „Beenden“ oder das schwarze Fenster schließen.
- **Braucht:** Python ab 3.10, sonst nichts. Kein Internet, kein Unreal, kein Blender.

| Datei | Wofür |
|---|---|
| `docs/FUNCTIONS.md` | Was es kann, Bedienung, Befehle, Felder |
| `docs/LIMITS.md` | Was es nicht kann. Wird bei jeder Verbesserung angepasst |
| `docs/ACCEPTANCE.md` | Abnahmetests aus dem Auftrag und ihr Ergebnis |
| `CHANGELOG.md` | Was sich wann geändert hat |
| `boardkit/tasks.py` | Liste lesen und schreiben |
| `boardkit/choose.py` | Auswahlregel und Arbeitsmodi |
| `boardkit/server.py`, `boardkit/web` | Board im Browser |
| `tests/test_board.py` | `python -m unittest discover -s tests` |

**Neues Projekt** (oder ein bestehendes anschließen):

`python -X utf8 <Pfad zu BoardKit>/board.py init "C:/Projekte/MeinProjekt" --owner Alex`

Legt `board.json`, `TASKS.md`, `Board.bat` und die Befehle `/board`, `/fullwork`, `/back` an und ergänzt `CLAUDE.md` und `.gitignore`. Vorhandenes wird nie überschrieben. Eine neue KI liest mit `board.py guide`, wie sie arbeitet, und mit `board.py handover`, was los ist.

**Sicherung und Rückweg:** Die Liste liegt in Git, vor größeren Umbauten einchecken. Zurück: `git checkout <Stand> -- TASKS.md`. Wer das Board nicht mehr will, löscht `Board.bat`, `board.json` und den Ordner `.board`; die Liste bleibt lesbares Markdown. In `.board` liegen nur Verlauf und Sitzung.
