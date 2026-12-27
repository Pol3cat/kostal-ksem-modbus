# Änderungen

## 0.2.1

- Die Installation läuft jetzt über eine ZIP-Datei am Release. Dadurch zählt GitHub die Downloads. An den Funktionen ändert sich nichts.

## 0.2.0

- Erkennt Wallboxen, Gruppen und zusätzliche Stromsensoren und legt sie als eigene Geräte an (bisher nur simuliert getestet).
- Neu: Blind- und Scheinenergie, gesamt und je Phase.
- Entitäten werden nur noch für Werte angelegt, die der KSEM wirklich liefert.
- README auch auf Englisch.

## 0.1.2

- Eigenes Symbol für die Integration (ab Home Assistant 2026.3 sichtbar).
- „Einspeisebegrenzung (KSEM-Status)“ heißt jetzt „Curtailment-Status (ungeklärt)“, weil der Status auch ohne aktive Begrenzung auf „an“ steht.
- README: Vorzeichen der Batterieleistung ergänzt.

## 0.1.1

- „Abregelung aktiv“ heißt jetzt „Einspeisebegrenzung (KSEM-Status)“ und ist bei neuen Installationen standardmäßig aus.
- README: Status nach dem Test an einem echten KSEM G2 aktualisiert.

## 0.1.0

- Erste Version.
