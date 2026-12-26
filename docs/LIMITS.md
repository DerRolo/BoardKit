# Was BoardKit nicht kann

Wird bei jeder Verbesserung angepasst.

| Nr. | Grenze | Was das heißt |
|---|---|---|
| B1 | Keine Messung des KI-Verbrauchs | „bis noch 20 Prozent übrig sind“ geht nicht. Das Board zeigt „nicht messbar“ und erfindet nichts |
| B2 | Es hält keine Sitzung offen und startet keine | Weiterarbeiten hängt an der KI-Sitzung und ihrem Wecker |
| B3 | Die Auswahl schätzt keine Kosten | Dauer und Tokens sind grobe Angaben von Hand, viele Karten haben noch keine |
| B4 | „Passt dazu“ heißt gleiche Kategorie und gleicher Bedarf | Ob derselbe Testlauf beide abdeckt, entscheidet, wer die Karte nimmt |
| B5 | Schreibt ein Programm die Liste genau im Augenblick des Ersetzens, kann dessen Änderung verloren gehen | Gemeint sind Millisekunden zwischen Prüfung und Austausch. Was noch nicht in Git war, ist dann weg |
| B6 | Notizen lassen sich im Board anhängen, aber nicht ändern oder löschen | Das geht im Texteditor |
| B7 | Ähnliche Meldungen erkennt es nur an gemeinsamen Wörtern | Zusammenführen entscheidet immer jemand |
| B8 | Rückgängig gilt für Priorität, Platz, Status, Felder und Zusammenführen | Text, Notizen, neue Karten und Archiv nimmt man von Hand zurück |
| B9 | Teilaufgaben haben nur offen und erledigt | Wer eine eigene Priorität braucht, macht eine Unterkarte daraus |
| B11 | „Läuft gerade“ heißt: Die KI hat sich in den letzten 45 Minuten an dieser Karte gemeldet | Bei langen Testläufen steht dort „kein Lebenszeichen“, obwohl gearbeitet wird |
| B12 | Änderungen im Texteditor stehen nicht im Verlauf | Sie bleiben erhalten, aber nur Git zeigt, was es war |
| B13 | Viele Karten haben noch keine Abnahme und keinen Bedarf | Die Abnahme wird beim Beginnen festgelegt, ohne sie geht `done` nicht |
| B14 | „Ähnlich“ bei neuen Aufgaben sucht nicht im Archiv | Vorher `list --all --find` |
| B15 | Liegt eine Nummer zweimal im Archiv, holt „zurückholen“ die neuere | Die ältere bleibt im Archiv und wird im Texteditor geholt |
| B10 | Getestet unter Windows mit Python 3.13 und Edge | andere Browser nicht geprüft |
