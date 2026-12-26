# BoardKit: Anleitung zum Durchgehen

Ein Aufgabenboard für den eigenen Rechner, das du und deine KI gemeinsam benutzen. Die Aufgaben stehen in einer Textdatei in deinem Projekt, nichts geht ins Internet.

## Du brauchst
- **Python** ab 3.10 (kostenlos auf python.org, beim Installieren „Add to PATH“ anhaken)
- **Claude Code** oder eine andere KI, die Befehle ausführen kann
- Git ist empfehlenswert, um Änderungen zurückholen zu können

## Einrichten
1. Den Ordner `BoardKit` an einen festen Platz entpacken, zum Beispiel `C:\Tools\BoardKit`. Später nicht mehr verschieben.
2. PowerShell öffnen und eintippen (beide Pfade und den Namen anpassen):
   ```
   python "C:\Tools\BoardKit\board.py" init "C:\Projekte\MeinProjekt" --owner Alex
   ```
3. Im Projektordner `Board.bat` doppelklicken. Das Board öffnet sich im Browser.
4. Eine erste Aufgabe anlegen, mit dem Knopf für eine neue Aufgabe.

Auf Mac oder Linux statt Schritt 3: `python3 /pfad/BoardKit/board.py serve` im Projektordner. Dort ist nichts ausprobiert.

## Deine KI starten
Die KI im Projektordner öffnen und diesen Text einfügen:

```
In diesem Projekt gibt es ein Aufgabenboard (BoardKit). Lies CLAUDE.md und führe den dort genannten Befehl "guide" aus, danach "handover". Sag mir in wenigen Zeilen auf Deutsch, was los ist und was du vorschlägst. Ändere noch nichts, warte auf meine Entscheidung.
```

Ist das Board noch leer und das Projekt schon angefangen, stattdessen:

```
In diesem Projekt gibt es ein Aufgabenboard (BoardKit). Lies CLAUDE.md und führe den dort genannten Befehl "guide" aus. Sieh dir dann das Projekt an und schlag mir die offenen Aufgaben als Liste vor. Trage sie erst nach meinem Ja mit "add" ins Board ein.
```

## Danach
- **Du** ordnest im Board: Was links in „Hoch“ oben steht, kommt zuerst dran.
- **Die KI** nimmt mit `next` die nächste Karte und hakt sie nur mit Nachweis ab.
- In Claude Code gibt es `/board` (Stand zeigen), `/fullwork` (allein weiterarbeiten) und `/back` (anhalten und berichten).
- **Neuer Chat oder andere KI:** denselben ersten Text wieder einfügen. `handover` sagt ihr, was zuletzt passiert ist.

## Wenn etwas nicht geht
- „Python fehlt“: Python installieren und das Fenster neu öffnen.
- „Keine board.json“: Der Befehl läuft im falschen Ordner, oder Schritt 2 fehlt.
- Alles Weitere: `docs/FUNCTIONS.md` und `docs/LIMITS.md`.
