# KOSTAL Smart Energy Meter (Modbus) für Home Assistant

[![Marketplace: Custom](https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg)](https://www.home-assistant.io/integrations/marketplace/)
[![Validate](https://github.com/Pol3cat/kostal-ksem-modbus/actions/workflows/validate.yml/badge.svg)](https://github.com/Pol3cat/kostal-ksem-modbus/actions/workflows/validate.yml)
[![Lizenz: MIT](https://img.shields.io/badge/Lizenz-MIT-green.svg)](LICENSE)

Liest den KOSTAL Smart Energy Meter (KSEM) lokal über Modbus TCP aus, ohne Cloud und ohne YAML. Die Integration liest nur und schreibt nichts ins Gerät.

*English: Local, read-only Home Assistant integration for the KOSTAL Smart Energy Meter via Modbus TCP. The user interface is available in English and German.*

> **Status:** Version 0.1.0 wurde bisher nur gegen einen simulierten KSEM getestet. Rückmeldungen von echten Geräten sind als [Issue](https://github.com/Pol3cat/kostal-ksem-modbus/issues) willkommen.

## Voraussetzungen

- Home Assistant 2026.1 oder neuer
- KOSTAL Smart Energy Meter im selben Netzwerk, am besten mit fester IP-Adresse
- **TCP Slave** in den Modbus-Einstellungen des KSEM aktiviert (Port 502)

Entwickelt für den KSEM G2. Die zugrunde liegende KOSTAL-Beschreibung gilt auch für den G1.

## Installation

### Mit dem Marketplace (Home Assistant 2026.11 und neuer)

[![Repository im Marketplace öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Pol3cat&repository=kostal-ksem-modbus&category=integration)

Oder von Hand:

1. **Einstellungen > Marketplace** öffnen und oben rechts **Aus Link hinzufügen** wählen.
2. `Pol3cat/kostal-ksem-modbus` eintragen und hinzufügen. Falls nötig, vorher GitHub verbinden und als Typ **Integration** wählen.
3. Die Seite des Repositorys öffnen und **Installieren** wählen.
4. Home Assistant neu starten.

Der Marketplace ersetzt HACS seit Home Assistant 2026.11.

### Mit HACS (Home Assistant 2026.10 und älter)

1. In HACS das Drei-Punkte-Menü öffnen und **Benutzerdefinierte Repositories** wählen.
2. `https://github.com/Pol3cat/kostal-ksem-modbus` eintragen, Typ **Integration**.
3. „KOSTAL Smart Energy Meter (Modbus)“ herunterladen und Home Assistant neu starten.

### Von Hand

Den Ordner `custom_components/kostal_ksem_modbus` nach `/config/custom_components/` kopieren und Home Assistant neu starten.

## Einrichtung

[![Integration hinzufügen](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=kostal_ksem_modbus)

Oder unter **Einstellungen > Geräte & Dienste > Integration hinzufügen** nach „KOSTAL Smart Energy Meter“ suchen.

| Feld | Standard | Bedeutung |
|---|---|---|
| IP-Adresse oder Hostname | – | Adresse des KSEM |
| Port | 502 | Modbus-TCP-Port |
| Unit-ID | 1 | Modbus-Geräteadresse |

Das Abfrageintervall lässt sich danach in den Optionen der Integration ändern: 2 bis 300 Sekunden, Standard 5. Energiezähler werden höchstens alle 30 Sekunden gelesen. Ändert sich die IP-Adresse, hilft **Neu konfigurieren** im Menü der Integration.

## Werte

Von 63 Entitäten sind 25 von Anfang an aktiv. Die übrigen lassen sich auf der Geräteseite einzeln aktivieren.

| Bereich | Aktiv | Zuschaltbar |
|---|---|---|
| Netz | Netzleistung, Bezug, Einspeisung, Frequenz, Leistungsfaktor | Blind- und Scheinleistung |
| Zähler | Energie Bezug und Einspeisung | Energie je Phase |
| Je Phase | Netzleistung, Spannung, Strom | Bezug, Einspeisung, Blind- und Scheinleistung, Leistungsfaktor |
| Energiefluss | Hausverbrauch (gesamt, aus PV, Batterie und Netz), PV-Leistung DC, Wechselrichter AC, Batterieleistung, Batterie-Ladestand, Abregelung aktiv | Netzleistung Energiemanager, Wechselrichter-Regelvorgabe |
| Wallbox | – | Ladeleistung (gesamt, aus PV, Batterie und Netz), Lademodus |

**Vorzeichen:** Die Netzleistung ist Bezug minus Einspeisung. Positiv bedeutet Bezug, negativ Einspeisung. Für die Batterieleistung nennt KOSTAL kein Vorzeichen; vergleiche sie einmal mit der Anzeige des Wechselrichters.

**Wallbox:** Die Werte betreffen nur Wallboxen, die der KSEM selbst verwaltet.

## Energie-Dashboard

„Netzbezug Energie“ und „Netzeinspeisung Energie“ eignen sich für das Energie-Dashboard. Ist dort schon ein anderer Zähler für denselben Netzanschluss eingetragen, nimm nur einen von beiden, sonst wird doppelt gezählt.

## Fehlersuche

| Problem | Lösung |
|---|---|
| „Keine Verbindung“ | IP-Adresse prüfen und **TCP Slave** im KSEM aktivieren. Ist Modbus-TLS eingeschaltet, nutzt der KSEM Port 802; das unterstützt die Integration nicht. |
| „Das Gerät antwortet, liefert aber keine KSEM-Messwerte“ | Unit-ID prüfen |
| Einzelne Werte „nicht verfügbar“ | Der KSEM liefert diesen Registerbereich nicht. Die Integration versucht es alle 15 Minuten erneut. |
| Einzelne Leistung „unbekannt“ | Der KSEM meldete einen unmöglichen Wert über 1 MW, der verworfen wurde. |

Für ein Issue bitte die Diagnosedaten anhängen (Menü der Integration, **Diagnose herunterladen**). IP-Adresse und Seriennummer sind darin nicht enthalten, Messwerte und Zählerstände schon.

## Technik

Gelesen wird ausschließlich mit Funktionscode 0x03. Zusätzliche Python-Pakete sind nicht nötig.

| Register | Inhalt |
|---|---|
| 0–145 | Momentanwerte |
| 512–759 | Energiezähler |
| 8192–8249 | Gerätedaten |
| 40972–41012 | Energiefluss und Wallbox |

Quelle: [KOSTAL-Schnittstellenbeschreibung MODBUS (PDF)](https://www.kostal-solar-electric.com/fileadmin/downloadcenter/kse/BA_KOSTAL_Interface_KSEM_DE.pdf), Softwarestand 2.6.0.

Tests ausführen:

```bash
pip install pytest-homeassistant-custom-component voluptuous-serialize
pytest
```

## Lizenz und Hinweis

[MIT-Lizenz](LICENSE). Dies ist ein privates Projekt und kein offizielles Produkt von KOSTAL. KOSTAL ist eine Marke des jeweiligen Inhabers.
