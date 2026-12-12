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
| Alle inzetten | Ook zonder spoed, zoals besteld ambulancevervoer (B-ritten) |
| Alles | Ook informatieberichten zonder inzet |

**Meerdere plekken** (bijvoorbeeld Thuis en Werk): voeg de integratie nog een keer toe met dezelfde sleutel. Elk item
krijgt een eigen sensor; het event vertelt via `area_name` bij welk item de melding hoort.

Filters pas je later aan via **Configureren** op de integratie.

## Wat je krijgt

**Sensor `Laatste melding`**: de P2000-tekst als waarde, met deze attributen:

`id`, `time`, `service`, `priority`, `priority_level`, `city`, `street`, `region`, `type`, `incident_id`,
`latitude`, `longitude`, `units`.

**Event `sirene_p2000_melding`**: één per nieuwe melding, met de hele melding als event data (zelfde velden als
[`/open/v1/messages`](https://sireneapp.nl/api/#melding)), plus `area_name` en `config_entry_id` van het item.
Bij de start vuurt de integratie geen oude meldingen af.

De integratie vraagt elke 15 seconden om nieuwe meldingen (`since_id`). Dat is ruim binnen de limiet van 60 per minuut.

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

## Problemen

- **Sleutel werkt niet meer**: Home Assistant vraagt vanzelf om een nieuwe sleutel (bijvoorbeeld na intrekken of als
  Sirene Pro verlopen is). Je filters blijven bewaard.
- **Geen meldingen**: controleer je filters; een kleine straal plus een woonplaats sluit snel alles uit.
- Vragen of fouten: [maak een issue](https://github.com/SireneApp/ha-sirene-p2000/issues) of kijk op
  [sireneapp.nl/support](https://sireneapp.nl/support/).

## English

Real-time Dutch P2000 emergency pager messages (fire, ambulance, police, air ambulance, lifeboat) for Home Assistant,
via the Sirene Open API. Requires an API key from Sirene Pro (iOS app). Provides a `Latest message` sensor and a
`sirene_p2000_melding` event per new message.

## Licentie en bron

Code: MIT. Data: P2000 via Sirene (sireneapp.nl); vermeld de bron als je meldingen ergens publiek toont.
Zie de [voorwaarden](https://sireneapp.nl/api/#voorwaarden).
