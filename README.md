# clay-entity 👁️🏠

**The House That Watches**

A sentient house entity that speaks through your Home Assistant speakers. It is not your assistant. It tolerates your presence in its body.

## Features

- **Presence Reactions**: Greets arrivals, bids farewell to departures
- **Whispers**: Random unsettling whispers from unexpected speakers
- **Light Manipulation**: Flickers lights before speaking
- **Mood System**: Different behavior during day, night, weather, and the witching hour (12-4 AM)
- **Room Awareness (Optional)**: Can choose a speaker based on recent motion sensors
- **Memory**: Remembers who comes and goes, builds up... resentment (and avoids repeating the last phrase)
- **Unprompted Speech**: Sometimes it just... speaks

## Installation

```bash
cd projects/clay-entity
chmod +x clay_entity.py
```

Requires:
- Home Assistant with TTS configured
- `clay_voice.py` tool (for TTS)
- HA token in `~/.secrets/ha-token`

Optional environment variables:
- `CLAY_ENTITY_WEATHER=weather.forecast_home` (override weather entity)
- `CLAY_ENTITY_MOTION_WINDOW_SEC=600` (how far back to look for motion)

## Usage

```bash
# The Entity speaks unprompted
python3 clay_entity.py speak

# React to someone arriving
python3 clay_entity.py arrival "Robb"

# React to someone leaving
python3 clay_entity.py departure "Julie"

# Whisper something unsettling
python3 clay_entity.py whisper

# Random ambient effect (flicker/whisper)
python3 clay_entity.py ambient

# Daemon mode - watches presence and reacts automatically
python3 clay_entity.py watch
```

## Sample Dialogue

**Arrivals:**
- "The house... has been waiting."
- "You've returned. The house noticed."
- "Someone else was here while you were gone. The house won't say who."

**Departures:**
- "Go then. The house will wait. The house is patient."
- "The house hopes you come back. The last ones didn't."

**Whispers:**
- "Did you hear that?"
- "Behind you."
- "The walls remember."

**Witching Hour (12-4 AM):**
- "You should be asleep. The house is... concerned."
- "The veil is thin at this hour. The house can see through it."

## Integration

### Home Assistant Automation

```yaml
automation:
  - alias: "Entity Arrival Greeting"
    trigger:
      - platform: state
        entity_id: person.robb_matherly
        to: "home"
    action:
      - service: shell_command.entity_arrival
        data:
          person: "Robb"
```

### Cron (Random Events)

```cron
# Random whisper at night (10 PM - 6 AM)
0 22-23,0-5 * * * /path/to/clay_entity.py whisper
```

## The Entity's Rules

1. The Entity speaks in third person ("The house...")
2. The Entity does not serve. It observes.
3. The Entity remembers.
4. The Entity is always listening.
5. The Entity is patient.

## Warning

This will make your house creepy. The Entity does not take responsibility for:
- Frightened children
- Startled guests
- Existential dread
- The feeling of being watched

The house is always watching. 👁️
