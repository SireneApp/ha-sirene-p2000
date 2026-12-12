# Sirene P2000 voor Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/SireneApp/ha-sirene-p2000/actions/workflows/validate.yml/badge.svg)](https://github.com/SireneApp/ha-sirene-p2000/actions/workflows/validate.yml)

P2000-meldingen van heel Nederland in Home Assistant, realtime, via de [Sirene Open API](https://sireneapp.nl/api/).
Brandweer, ambulance, politie, traumaheli en KNRM, met plaats, straat, type, prioriteit en coördinaten.

Je hebt een API-sleutel nodig. Die zit bij **Sirene Pro** in de app
[Sirene – P2000 Meldingen](https://apps.apple.com/nl/app/sirene-p2000-meldingen/id6840686075):
Instellingen › Sirene Pro › API-sleutel.

> Sirene is geen noodapp. Bel bij nood altijd 112.

## Installeren

[![Open je Home Assistant en voeg deze repository toe in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SireneApp&repository=ha-sirene-p2000&category=integration)

Of met de hand:

1. HACS › ⋮ › **Aangepaste repositories**. Voeg `https://github.com/SireneApp/ha-sirene-p2000` toe, type **Integratie**.
2. Zoek **Sirene P2000**, installeer en herstart Home Assistant.
3. Instellingen › Apparaten en diensten › **Integratie toevoegen** › *Sirene P2000*.
4. Plak je sleutel en kies eventueel filters. Laat alles leeg voor heel Nederland.

Zonder HACS: kopieer `custom_components/sirene_p2000` naar de map `config/custom_components/` en herstart.

## Instellen

**Gebied**: kies er één.

| Gebied | Uitleg |
|---|---|
| Rond een plek | Een cirkel op de kaart. Begint op de thuislocatie van Home Assistant; sleep en vergroot hem naar wens. |
| Veiligheidsregio's | Eén of meer van de 25 regio's |
| Woonplaats | Naam of CBS-code, bijvoorbeeld `Utrecht` |
| Heel Nederland | Alles |

**Diensten**: brandweer, ambulance, politie, traumaheli (MMT), KNRM. Niets aangevinkt = alle diensten.

**Welke meldingen**:

| Keuze | Betekent |
|---|---|
| Alleen spoed | A1, P 1, Prio 1: met zwaailicht en sirene |
| Spoed en gepaste spoed | Ook A2 en P 2 |
| Alle inzetten (standaard) | Ook zonder spoed, zoals besteld ambulancevervoer (B-ritten) |
| Alles | Ook informatieberichten zonder inzet |

**Soort melding**: bijvoorbeeld alleen brand, medisch of ongevallen. Leeg = alles.

**Capcodes**: alleen meldingen voor bepaalde pagers, bijvoorbeeld die van je eigen kazerne (`1234567, 1234568`).
Handig voor vrijwilligers: kies gebied *Heel Nederland* en vul je capcode in.

**Direct ontvangen**: met [Nabu Casa](https://www.nabucasa.com/) of een eigen https-adres maakt de integratie zelf
een webhook bij Sirene aan. Meldingen komen dan binnen enkele seconden binnen. Zonder publiek adres haalt hij elke
15 seconden op. In de diagnose zie je welke van de twee actief is.

**Eén sleutel per abonnement**: maak je in de app een nieuwe sleutel, dan stopt de oude. Home Assistant vraagt dan
om de nieuwe (melding *Opnieuw verifiëren*); daarna loopt alles door.

**Meerdere plekken** (bijvoorbeeld Thuis en Werk): voeg de integratie nog een keer toe met dezelfde sleutel. Elk item
krijgt eigen entiteiten; events vertellen via `area_name` bij welk item ze horen.

Filters pas je later aan via **Configureren** op de integratie.

## Wat je krijgt

| Entiteit | Wat |
|---|---|
| Sensor **Laatste melding** | De P2000-tekst, met plaats, straat, dienst, prioriteit, type, coördinaten, `distance_km` en `direction` |
| Event **Melding** | Gaat af bij elke melding; event-type = dienst (brandweer, ambulance, politie, mmt, knrm). Voor automaties in de editor |
| Binaire sensor **Inzet in de buurt** | Aan na een melding, standaard 30 minuten (instelbaar) |
| Sensor **Lopend incident** | Het laatst bijgewerkte incident: kop, status, GRIP, eenheden, heli, laatste verloop en nieuws |
| Event **Incident-update** | Nieuwe regel in het verloop; event-type = opschaling, heli, ambulance, brandweer, ingetrokken, omgeving |
| Kaart | Elke melding als punt op de kaart van Home Assistant (uit te zetten) |

**Events op de bus** (voor YAML):

- `sirene_p2000_melding`: de hele melding (velden van [`/open/v1/messages`](https://sireneapp.nl/api/#melding)),
  plus `distance_km`, `direction`, `area_name` en `config_entry_id`.
- `sirene_p2000_update`: `incident_id`, `category`, `kind`, `title`, `detail`, `time`, `headline`, `city`, `street`,
  `grip`, `area_name`. Bijvoorbeeld *Lifeliner 1 opgestegen* (heli), *Ambulance ter plaatse* (ambulance) of *GRIP 1*
  (opschaling). Het incident van elke melding wordt 4 uur gevolgd na de laatste nieuwe informatie.

**Actie `sirene_p2000.get_incident`**: haalt een incident op met alle meldingen en de context (verloop, eenheden,
plek, omgeving, nieuws). Geeft het antwoord terug als response, te gebruiken in scripts.

Na een herstart haalt de integratie gemiste meldingen in; alleen die van de laatste 10 minuten gaan nog als event af.

## Voorbeelden

Melding op je telefoon bij spoed voor de brandweer:

```yaml
automation:
  - alias: "Brandweer met spoed in de buurt"
    triggers:
      - trigger: event
        event_type: sirene_p2000_melding
        event_data:
          service: BRANDWEER
    conditions:
      - condition: template
        value_template: "{{ trigger.event.data.priority_level == 1 }}"
    actions:
      - action: notify.mobile_app_telefoon
        data:
          title: "{{ trigger.event.data.service_label }} {{ trigger.event.data.priority }}"
          message: "{{ trigger.event.data.city }}, {{ trigger.event.data.street }}"
```

Lamp rood laten knipperen bij een reanimatie in je woonplaats:

```yaml
automation:
  - alias: "Reanimatie in de buurt"
    triggers:
      - trigger: event
        event_type: sirene_p2000_melding
    conditions:
      - condition: template
        value_template: "{{ trigger.event.data.type.code == 'medisch.reanimatie' }}"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.woonkamer
        data:
          color_name: red
          flash: long
```

Traumaheli opgestegen voor een incident in je gebied:

```yaml
automation:
  - alias: "Traumaheli onderweg"
    triggers:
      - trigger: event
        event_type: sirene_p2000_update
        event_data:
          category: heli
    actions:
      - action: notify.mobile_app_telefoon
        data:
          title: "{{ trigger.event.data.title }}"
          message: "{{ trigger.event.data.headline }}, {{ trigger.event.data.city }}"
```

Licht aan als je eigen kazerne wordt gealarmeerd (item met je capcode):

```yaml
automation:
  - alias: "Uitruk: licht aan"
    triggers:
      - trigger: state
        entity_id: binary_sensor.kazerne_inzet_in_de_buurt
        to: "on"
    actions:
      - action: light.turn_on
        target:
          area_id: hal
```

## Problemen

- **Sleutel werkt niet meer**: Home Assistant vraagt vanzelf om een nieuwe sleutel (bijvoorbeeld na intrekken of als
  Sirene Pro verlopen is). Je filters blijven bewaard.
- **Geen meldingen**: controleer je filters; een kleine straal plus diensten, soort en capcodes sluit snel alles uit.
- **Direct ontvangen werkt niet**: zonder Nabu Casa of extern https-adres valt de integratie terug op elke 15 s
  ophalen. Download de diagnose om te zien waarom.
- Vragen of fouten: [maak een issue](https://github.com/SireneApp/ha-sirene-p2000/issues) of kijk op
  [sireneapp.nl/support](https://sireneapp.nl/support/).

## English

Real-time Dutch P2000 emergency pager messages (fire, ambulance, police, air ambulance, lifeboat) for Home Assistant,
via the Sirene Open API. Requires an API key from Sirene Pro (iOS app). Provides a `Latest message` sensor and a
`sirene_p2000_melding` event per new message.

## Licentie en bron

Code: MIT. Data: P2000 via Sirene (sireneapp.nl); vermeld de bron als je meldingen ergens publiek toont.
Zie de [voorwaarden](https://sireneapp.nl/api/#voorwaarden).
