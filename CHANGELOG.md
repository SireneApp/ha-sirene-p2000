# Wijzigingen

## 1.2.1

- De integratie stelt zich voor aan Sirene (`User-Agent: Sirene-HA/<versie>`), zodat we zien welke versie er draait.
- Uitleg: er hoort één API-sleutel bij een Sirene Pro-abonnement. Maak je in de app een nieuwe, dan stopt de oude;
  Home Assistant vraagt je dan om de nieuwe sleutel. Je webhook gaat vanzelf mee.

## 1.2.0 (12-12-2026)
- **Incident-updates**: het incident van elke melding wordt 4 uur gevolgd. Nieuwe regels in het verloop (opschaling,
  GRIP, traumaheli opgestegen/geland, ambulance of brandweer vertrokken/ter plaatse, ingetrokken, verkeer) worden event
  `sirene_p2000_update` en een trigger op de event-entiteit **Incident-update**. Sensor **Lopend incident** met
  status, GRIP, eenheden, heli en het laatste verloop.
- **Direct ontvangen**: met Nabu Casa of een eigen https-adres komen meldingen binnen enkele seconden binnen via een
  webhook; anders elke 15 seconden.
- **Capcodes en soort melding** als filter (bijvoorbeeld alleen je eigen kazerne, of alleen brand).
- **Event-entiteit Melding**: automaties maken in de editor, zonder YAML (event-type = dienst).
- **Binaire sensor Inzet in de buurt**: aan na een melding, tijd instelbaar.
- **Op de kaart**: elke melding als punt op de kaart van Home Assistant.
- **Afstand en richting** bij elke melding (`distance_km`, `direction`).
- **Actie `sirene_p2000.get_incident`**: haal een incident op met verloop, eenheden, plek en nieuws.
- **Inhalen na een herstart**: gemiste meldingen van de laatste 10 minuten komen alsnog binnen.
- Bij te veel verzoeken wacht de integratie netjes (Retry-After).
- Diagnose downloaden (zonder sleutel en geheimen).
- Standaard **Alle inzetten** in plaats van Alles.

## 1.1.0 (12-12-2026)
- Gebied kiezen: rond een plek (kaart), veiligheidsregio's, woonplaats of heel Nederland.
- Welke meldingen in gewone taal; diensten met hun naam; meerdere plekken per sleutel.

## 1.0.0 (12-12-2026)
- Eerste uitgave: sensor Laatste melding en event `sirene_p2000_melding`.
