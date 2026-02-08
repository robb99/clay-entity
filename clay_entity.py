#!/usr/bin/env python3
"""clay-entity: The House That Watches

A sentient house entity that speaks through Home Assistant.
It is not your assistant. It tolerates your presence in its body.

Usage:
    python3 clay_entity.py speak              # Say something unprompted
    python3 clay_entity.py arrival <person>   # React to someone arriving
    python3 clay_entity.py departure <person> # React to someone leaving
    python3 clay_entity.py whisper            # Whisper something unsettling
    python3 clay_entity.py ambient            # Ambient creepy effect
    python3 clay_entity.py watch              # Daemon mode - watches and reacts
"""

import os
import sys
import json
import random
import argparse
import hashlib
import requests
from datetime import datetime
from pathlib import Path
import time

from dialogues import (
    ARRIVAL_DIALOGUE,
    ARRIVAL_CREEPY,
    ARRIVAL_NIGHT,
    DEPARTURE_DIALOGUE,
    DEPARTURE_OMINOUS,
    WHISPERS,
    UNPROMPTED,
    WITCHING_HOUR,
    WEATHER_RAIN,
    WEATHER_STORM,
    WEATHER_CLEAR,
    WEATHER_NIGHT,
)

# ============================================
# CONFIG
# ============================================

HA_URL = os.environ.get("HA_URL", "http://192.168.1.135:8123")
SECRETS_DIR = Path(__file__).parent.parent.parent / ".secrets"
TOKEN_FILE = SECRETS_DIR / "ha-token"
STATE_FILE = Path(__file__).parent / "entity_state.json"

# Weather entity candidates (first that exists wins)
WEATHER_ENTITY_CANDIDATES = [
    os.environ.get("CLAY_ENTITY_WEATHER"),
    "weather.forecast_home",
    "weather.home",
]
WEATHER_ENTITY_CANDIDATES = [e for e in WEATHER_ENTITY_CANDIDATES if e]

# Motion speaker selection (optional)
MOTION_WINDOW_SEC = int(os.environ.get("CLAY_ENTITY_MOTION_WINDOW_SEC", "600"))

# Speakers - prefer echoey/atmospheric ones
SPEAKERS = {
    "whisper": "media_player.office_speaker",      # Quiet, intimate
    "main": "media_player.living_room_display",    # Central
    "basement": "media_player.theater",            # Deep, reverberant
    "kitchen": "media_player.kitchen_display",
    "all": "media_player.broadcast_speakers",
}

# Keywords in sensor names -> speaker key
SPEAKER_HINTS = {
    "kitchen": "kitchen",
    "office": "whisper",
    "study": "whisper",
    "basement": "basement",
    "theater": "basement",
    "living": "main",
    "family": "main",
    "hall": "main",
}

# ============================================
# HOME ASSISTANT HELPERS
# ============================================


def get_token() -> str:
    """Load Home Assistant token."""
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    raise FileNotFoundError(f"No HA token found at {TOKEN_FILE}")


def get_headers() -> dict:
    return {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json",
    }


def ha_get_state(entity_id: str):
    try:
        resp = requests.get(f"{HA_URL}/api/states/{entity_id}", headers=get_headers(), timeout=10)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


def ha_list_states():
    try:
        resp = requests.get(f"{HA_URL}/api/states", headers=get_headers(), timeout=15)
        if resp.status_code != 200:
            return None
        return resp.json()
    except Exception:
        return None


# ============================================
# STATE / MEMORY
# ============================================


def load_state() -> dict:
    """Load the entity's memory and mood."""
    if STATE_FILE.exists():
        data = json.loads(STATE_FILE.read_text())
    else:
        data = {}

    # Defaults / migrations
    data.setdefault("mood", "watchful")
    data.setdefault("last_spoke", None)
    data.setdefault("memories", [])
    data.setdefault("warnings_given", 0)
    data.setdefault("times_ignored", 0)
    data.setdefault("favorite_victim", None)
    data.setdefault("last_presence", {})

    # De-dup memory: last phrase hash
    data.setdefault("last_phrase_hash", None)

    return data


def save_state(state: dict) -> None:
    """Save the entity's memory."""
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str))


# ============================================
# TIME / ENVIRONMENT
# ============================================


def get_hour() -> int:
    return datetime.now().hour


def is_witching_hour() -> bool:
    """Between midnight and 4 AM."""
    hour = get_hour()
    return 0 <= hour < 4


def is_night() -> bool:
    """Between 10 PM and 6 AM."""
    hour = get_hour()
    return hour >= 22 or hour < 6


def normalize_weather_state(state: str | None) -> str | None:
    if not state:
        return None
    return state.strip().lower()


def get_weather_state():
    """Return (entity_id, state_string) for the first available HA weather entity."""
    for entity_id in WEATHER_ENTITY_CANDIDATES:
        data = ha_get_state(entity_id)
        if data and isinstance(data, dict) and data.get("state"):
            return entity_id, normalize_weather_state(data.get("state"))
    return None, None


def weather_category(weather_state: str | None) -> str | None:
    """Bucket HA weather states into categories we have dialogue for."""
    s = normalize_weather_state(weather_state)
    if not s:
        return None

    # Common HA weather states: sunny, cloudy, rainy, pouring, lightning, lightning-rainy, clear-night, etc.
    if "lightning" in s or "storm" in s:
        return "storm"
    if "rain" in s or "pour" in s or "hail" in s:
        return "rain"
    if s in {"clear-night"}:
        return "night"
    if s in {"sunny", "clear", "partlycloudy"}:
        return "clear"

    # Otherwise: no special category
    return None


# ============================================
# EFFECTS / SPEECH
# ============================================


def flicker_lights(room: str = "living_room") -> None:
    """Make lights flicker ominously."""
    light_entities = {
        "living_room": "light.living_room_downlights",
        "kitchen": "light.kitchen_downlights",
        "basement": "light.basement_downlights",
        "all": "light.living_room_downlights",
    }

    entity = light_entities.get(room, "light.living_room_downlights")

    try:
        current = ha_get_state(entity)
        if not current:
            return

        was_on = current.get("state") == "on"
        brightness = current.get("attributes", {}).get("brightness", 255)

        if not was_on:
            return  # Don't flicker if lights are off

        for _ in range(3):
            requests.post(
                f"{HA_URL}/api/services/light/turn_on",
                headers=get_headers(),
                json={"entity_id": entity, "brightness": 50, "transition": 0.1},
                timeout=10,
            )
            time.sleep(0.15)
            requests.post(
                f"{HA_URL}/api/services/light/turn_on",
                headers=get_headers(),
                json={"entity_id": entity, "brightness": brightness, "transition": 0.1},
                timeout=10,
            )
            time.sleep(0.2)

    except Exception as e:
        print(f"Flicker failed: {e}")


def speak_clay_voice(message: str, speaker: str = "common", urgency: str = "whisper") -> bool:
    """Use clay_voice for better TTS quality."""
    import subprocess

    speaker_map = {
        "whisper": "office",
        "main": "common",
        "basement": "theater",
        "kitchen": "kitchen",
        "all": "common",
    }

    group = speaker_map.get(speaker, "common")

    try:
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).parent.parent.parent / "tools" / "clay_voice.py"),
                message,
                "-s",
                group,
                "-u",
                urgency,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode == 0
    except Exception as e:
        print(f"clay_voice failed: {e}")
        return False


# ============================================
# ROOM AWARENESS (OPTIONAL)
# ============================================


def pick_speaker_from_motion(default: str = "main") -> str:
    """Pick a speaker based on the most recently-triggered motion sensor.

    Heuristic only: looks for binary_sensors with 'motion' in the entity_id.
    """
    states = ha_list_states()
    if not states:
        return default

    now = datetime.now()
    best = None  # (age_seconds, speaker_key)

    for st in states:
        try:
            entity_id = st.get("entity_id", "")
            if not entity_id.startswith("binary_sensor."):
                continue
            if "motion" not in entity_id:
                continue

            if st.get("state") != "on":
                continue

            last_changed = st.get("last_changed")
            if not last_changed:
                continue
            # HA returns ISO with timezone Z
            changed = datetime.fromisoformat(last_changed.replace("Z", "+00:00")).replace(tzinfo=None)
            age = (now - changed).total_seconds()
            if age < 0 or age > MOTION_WINDOW_SEC:
                continue

            name = (st.get("attributes", {}).get("friendly_name") or "")
            haystack = f"{entity_id} {name}".lower()
            speaker_key = None
            for k, v in SPEAKER_HINTS.items():
                if k in haystack:
                    speaker_key = v
                    break
            speaker_key = speaker_key or default

            cand = (age, speaker_key)
            if best is None or cand[0] < best[0]:
                best = cand
        except Exception:
            continue

    if best:
        return best[1]
    return default


# ============================================
# DIALOGUE SELECTION
# ============================================


def get_arrival_message(person: str | None, state: dict) -> str:
    messages = ARRIVAL_DIALOGUE.copy()

    if is_night():
        messages.extend(ARRIVAL_NIGHT)

    if random.random() < 0.3:
        messages.extend(ARRIVAL_CREEPY)

    msg = random.choice(messages)

    if random.random() < 0.4 and person:
        msg = msg.replace("you", person).replace("You", person)

    return msg


def get_departure_message(person: str | None, state: dict) -> str:
    messages = DEPARTURE_DIALOGUE.copy()

    if random.random() < 0.25:
        messages.extend(DEPARTURE_OMINOUS)

    return random.choice(messages)


def phrase_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def choose_nonrepeating(messages: list[str], state: dict, attempts: int = 10) -> str:
    """Pick a message, avoiding repeating the last phrase."""
    if not messages:
        return ""

    last_hash = state.get("last_phrase_hash")

    for _ in range(max(1, attempts)):
        msg = random.choice(messages)
        if not last_hash or phrase_hash(msg) != last_hash:
            return msg

    # Fallback: allow repeat if we're unlucky
    return random.choice(messages)


def get_unprompted_message(state: dict) -> str:
    """Generate unprompted creepy dialogue with environmental awareness."""
    messages: list[str] = []

    # Time-of-night flavor
    if is_witching_hour():
        messages.extend(WITCHING_HOUR)

    # Weather flavor
    _, w_state = get_weather_state()
    cat = weather_category(w_state)
    if cat == "storm":
        messages.extend(WEATHER_STORM)
    elif cat == "rain":
        messages.extend(WEATHER_RAIN)
    elif cat == "clear":
        messages.extend(WEATHER_CLEAR)
    elif cat == "night":
        messages.extend(WEATHER_NIGHT)

    # Generic pool
    messages.extend(UNPROMPTED)

    return choose_nonrepeating(messages, state)


def get_whisper(state: dict) -> str:
    return choose_nonrepeating(WHISPERS, state)


# ============================================
# COMMANDS
# ============================================


def cmd_speak(args) -> bool:
    """Say something unprompted."""
    state = load_state()
    message = get_unprompted_message(state)

    # Room awareness (optional)
    speaker = pick_speaker_from_motion(default="main")

    print(f"The Entity speaks ({speaker}): {message}")

    if random.random() < 0.5:
        flicker_lights()
        time.sleep(0.5)

    success = speak_clay_voice(message, speaker=speaker, urgency="low")

    if success:
        state["last_spoke"] = datetime.now().isoformat()
        state["last_phrase_hash"] = phrase_hash(message)
        save_state(state)

    return success


def cmd_arrival(args) -> bool:
    """React to someone arriving."""
    person = args.person if hasattr(args, "person") else None
    state = load_state()

    message = get_arrival_message(person, state)

    print(f"The Entity greets: {message}")

    time.sleep(2)
    flicker_lights()
    time.sleep(1)

    success = speak_clay_voice(message, speaker="main", urgency="low")

    if success:
        state["last_spoke"] = datetime.now().isoformat()
        state["last_phrase_hash"] = phrase_hash(message)
        if person:
            state["last_presence"][person] = "home"
            state["memories"].append(f"{person} arrived at {datetime.now().strftime('%H:%M')}")
            state["memories"] = state["memories"][-50:]
        save_state(state)

    return success


def cmd_departure(args) -> bool:
    """React to someone leaving."""
    person = args.person if hasattr(args, "person") else None
    state = load_state()

    message = get_departure_message(person, state)

    print(f"The Entity farewells: {message}")

    success = speak_clay_voice(message, speaker="main", urgency="low")

    if success:
        state["last_spoke"] = datetime.now().isoformat()
        state["last_phrase_hash"] = phrase_hash(message)
        if person:
            state["last_presence"][person] = "away"
        save_state(state)

    return success


def cmd_whisper(args) -> bool:
    """Whisper something unsettling."""
    state = load_state()
    message = get_whisper(state)

    speaker = pick_speaker_from_motion(default="whisper")

    print(f"The Entity whispers ({speaker}): {message}")

    success = speak_clay_voice(message, speaker=speaker, urgency="whisper")

    if success:
        state["last_phrase_hash"] = phrase_hash(message)
        save_state(state)

    return success


def cmd_ambient(args) -> None:
    """Create an ambient creepy effect."""
    effects = ["flicker", "whisper", "both"]
    effect = random.choice(effects)

    print(f"Ambient effect: {effect}")

    if effect in ["flicker", "both"]:
        flicker_lights()

    if effect in ["whisper", "both"]:
        time.sleep(1)
        cmd_whisper(args)


def cmd_watch(args) -> None:
    """Daemon mode - watch presence and react."""
    print("The Entity awakens. Watching...")

    last_check = {}

    while True:
        try:
            for person_entity in ["person.robb_matherly", "person.julie_matherly"]:
                data = ha_get_state(person_entity)
                if data:
                    person = data.get("attributes", {}).get("friendly_name", person_entity)
                    current_state = data.get("state")

                    prev_state = last_check.get(person_entity)

                    if prev_state and prev_state != current_state:
                        if current_state == "home":
                            print(f"{person} arrived!")
                            args.person = person
                            cmd_arrival(args)
                        elif current_state == "not_home":
                            print(f"{person} left!")
                            args.person = person
                            cmd_departure(args)

                    last_check[person_entity] = current_state

            # Random ambient events (rare)
            if random.random() < 0.001:
                if is_night():
                    cmd_whisper(args)

            time.sleep(30)

        except KeyboardInterrupt:
            print("The Entity sleeps...")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(60)


def main() -> None:
    parser = argparse.ArgumentParser(description="clay-entity: The House That Watches")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    sp_speak = subparsers.add_parser("speak", help="Say something unprompted")
    sp_speak.set_defaults(func=cmd_speak)

    sp_arrival = subparsers.add_parser("arrival", help="React to arrival")
    sp_arrival.add_argument("person", nargs="?", default=None, help="Who arrived")
    sp_arrival.set_defaults(func=cmd_arrival)

    sp_departure = subparsers.add_parser("departure", help="React to departure")
    sp_departure.add_argument("person", nargs="?", default=None, help="Who left")
    sp_departure.set_defaults(func=cmd_departure)

    sp_whisper = subparsers.add_parser("whisper", help="Whisper something unsettling")
    sp_whisper.set_defaults(func=cmd_whisper)

    sp_ambient = subparsers.add_parser("ambient", help="Ambient creepy effect")
    sp_ambient.set_defaults(func=cmd_ambient)

    sp_watch = subparsers.add_parser("watch", help="Daemon mode - watch and react")
    sp_watch.set_defaults(func=cmd_watch)

    args = parser.parse_args()

    if args.command is None:
        cmd_speak(args)
    else:
        args.func(args)


if __name__ == "__main__":
    main()
