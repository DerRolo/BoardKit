# Changelog

## 0.7.0, 26.12.2026
- **`init`:** richtet jedes Projekt für das Board ein, ohne etwas zu überschreiben. Vorlagen in `boardkit/template`.
- **`guide`:** Anleitung für eine neue KI, samt Übergabe.

## 0.6.0, 25.12.2026
- **Bereiche:** `areas` in `board.json` gibt jeder Kategorie Kürzel, Namen, Symbol und feste Farbe. Karten haben breiten Rand, zarten Hintergrund, Symbol und Namen. Die Legende oben filtert mit einem Klick. Rot bleibt für Warnungen.
- **Neue Nummern:** Kürzel und Zahl, etwa `OBJ-414`. Unterkarten heißen wie ihre große Karte mit Punkt, etwa `OBJ-414.1` oder `F9.1`. Alte Nummern bleiben, eine Nummer ändert sich nie, auch nicht mit der Kategorie.
- **Neue Karten brauchen einen Bereich,** Unterkarten übernehmen ihn von der großen Karte. `mode --only MAP` versteht auch das Kürzel.

## 0.5.0, 25.12.2026
- **`feedback`:** listet nur neue Rückmeldungen aus dem Spiel, ohne Grafikblock, mit Vorschlägen für passende Karten und den Bildern auf ein bis zwei Übersichten. Zeigt, welche nach dem Erledigen gelöscht werden könnten, löscht aber nichts. Ordner in `board.json` unter `feedback`.
- **Feld `Rückmeldung`:** Karten merken sich, aus welchen Rückmeldungen sie stammen. Zusammengeführte Karten geben sie weiter.

## 0.4.0, 25.12.2026
- **Unterkarten:** Feld `Gehört zu`, eine Ebene. Die große Karte zeigt alle Unterkarten mit Stand über Spalten hinweg, jede Unterkarte ihre große. Zusammengehöriges leuchtet bei Maus und Tastatur auf.
- **Fertig und `next`:** Eine große Karte lässt sich erst abschließen, wenn alle Unterkarten es sind; eine wieder geöffnete öffnet sie mit. `next` und `take` kennen nur Unterkarten. Freigabe, Zurückgestellt und Braucht der großen gelten auch für sie.
- **Prüfstufe:** neues Feld mit schnell, sichtbar, Kern.
- **`max_begun` in `board.json`:** so viele Karten dürfen höchstens „In Arbeit“ sein, `take` verweigert mehr.

## 0.3.0, 25.12.2026
Nach dem zweiten Nein des unabhängigen Prüfers, 21 Punkte.
- **Archiv:** Zurückholen löscht nie eine zweite Karte gleicher Nummer und legt den fehlenden Abschnitt an. Priorität und Kategorie gehen mit ins Archiv.
- **Verschieben:** Rückgängig nimmt auch die Plätze zurück, die andere Karten dabei bekamen. Ist die Zielkarte verschwunden, wird gefragt statt ans Ende gelegt. Zusammengeführte Karten ändern nicht mehr die Hauptkarte.
- **Karte im Board:** Eine Teilaufgabe abhaken lässt alles Getippte stehen. `Fest` steht oben. Die Suche findet auch Abnahme, Frage, Grund und Nachweis.
- **Was dem Besitzer gehört:** Priorität, Rang, Fest, Zurück und Freigabe ändert die KI nur mit `--why`. Begonnen wird nur mit `take`, `done` verlangt eine Abnahme und keine offene Freigabe. Zusammenführen nimmt die Freigabe mit. `text` überschreibt nichts, was die KI nicht gesehen hat.
- **Modi:** Endzeit und Bereich werden nur enger. `--only F1` meint nur F1. `--light` startet UE5 nur für Karten, die als kurz bekannt sind.
- **Wiederaufnahme:** `next` und Board nennen angefangene Karten, an denen niemand arbeitet. `handover` blickt 24 Stunden zurück. Jede Regression bleibt stehen.
- **Dritte Prüfung, sechs Punkte:** Fest, Priorität und Rang brauchen das Wort auch dann, wenn die Karte sie nur aus dem Abschnitt hat. Offene Kästchen ohne Karte stehen unter Hinweise. Zusammengeführte Karten lassen sich nicht versehentlich weiterreichen. Bei Textkonflikten stehen beide Fassungen im Verlauf, Fettschrift bleibt. Voraussetzungen blockierter Karten kommen zuerst.
- **Vierte Prüfung:** Weiterarbeiten setzt die Grenze „zweimal vorziehen“ nicht zurück. Neue Karten bekommen Fest und Rang nur auf Michas Wort. Teilaufgaben zusammengeführter Karten lassen sich abhaken. Von Hand eingetragene Werte bleiben beim Speichern stehen. Feste Karten haben eine eigene Reihenfolge. Lose offene Punkte stehen unter Hinweise.
- **Neue Felder:** Prüfungen, CPU, Programme, Unterbrechbar, Tags.

## 0.2.0, 25.12.2026
Nach dem Nein des unabhängigen Prüfers, 15 Punkte.
- **Grenzen halten:** Neue Modi kommen zu den alten dazu, `mode` allein zeigt nur an, `--free` hebt auf. Verbote gelten auch für begonnene Karten.
- **Kein Text geht verloren:** Felder werden an ihrer Stelle geändert, doppelte und umbrochene Zeilen bleiben erhalten.
- **Befehlszeile gegen Board:** Was sich geändert hat, seit die KI es sah, überschreibt sie nicht mehr.
- **Zusammenführen und Archiv:** Wer auf eine Dublette wartet, wartet auf die Hauptkarte. In Erledigtes wird nichts zusammengeführt. Rückgängig trennt vollständig. Archiviertes zählt als erledigt und bleibt durchsuchbar.
- **Auswahl:** Das Board zeigt genau die Reihenfolge, nach der gewählt wird. Voraussetzungen kommen auch bei `--only` dran.
- **Neu:** Filter Priorität, Verlauf in der Karte, Nur-Lesen bei kaputter Liste, Befehle `tick`, `text`, `archive`, `unarchive`, Nachweise in `handover`, `owner` und `begun` in `board.json`.

## 0.1.0, 25.12.2026
Erste Fassung nach dem Auftrag „Lokales Kanban-Board und autonome Aufgabensteuerung“.
- Liste lesen und zeilengenau ändern, Sperre, Abgleich bei gleichzeitigen Änderungen, Verlauf, Rückgängig
- Board mit zwei Kartenansichten, Karte, Filter, Fragen, Hinweise, Archiv, Verlauf, hell und dunkel
- Auswahlregel, Arbeitsmodi, Übergabe, Befehlszeile

**Beim Testen gefunden und behoben**
- Der Start suchte alle Anschlüsse ab und brauchte dafür bis zu 40 Sekunden.
- Verschieben ans Ende einer langen Spalte schrieb die Liste über hundert Mal, jetzt einmal.
- Eine Änderung von außen direkt nach dem Öffnen blieb unbemerkt.
