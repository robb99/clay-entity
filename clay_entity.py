#!/usr/bin/env python3
"""
clay-entity: The House That Watches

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
import requests
from datetime import datetime, timedelta
from pathlib import Path
import time

# Configuration
HA_URL = "http://192.168.1.135:8123"
SECRETS_DIR = Path(__file__).parent.parent.parent / ".secrets"
TOKEN_FILE = SECRETS_DIR / "ha-token"
STATE_FILE = Path(__file__).parent / "entity_state.json"

# Speakers - prefer echoey/atmospheric ones
SPEAKERS = {
    "whisper": "media_player.office_speaker",      # Quiet, intimate
    "main": "media_player.living_room_display",    # Central
    "basement": "media_player.theater",            # Deep, reverberant
    "kitchen": "media_player.kitchen_display",
    "all": "media_player.broadcast_speakers",
}

# The Entity's voice settings
ENTITY_VOICE = {
    "rate": 0.75,      # Slow
    "pitch": -3,       # Deep
    "volume": 0.4,     # Quiet but present
}

def get_token():
    """Load Home Assistant token."""
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    raise FileNotFoundError(f"No HA token found at {TOKEN_FILE}")

def get_headers():
    return {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json"
    }

def load_state():
    """Load the entity's memory and mood."""
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text())
    return {
        "mood": "watchful",
        "last_spoke": None,
        "memories": [],
        "warnings_given": 0,
        "times_ignored": 0,
        "favorite_victim": None,
        "last_presence": {},
    }

def save_state(state):
    """Save the entity's memory."""
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str))

def get_hour():
    return datetime.now().hour

def is_witching_hour():
    """Between midnight and 4 AM."""
    hour = get_hour()
    return 0 <= hour < 4

def is_night():
    """Between 10 PM and 6 AM."""
    hour = get_hour()
    return hour >= 22 or hour < 6

def flicker_lights(room="living_room"):
    """Make lights flicker ominously."""
    # Find lights in the room
    light_entities = {
        "living_room": "light.living_room_downlights",
        "kitchen": "light.kitchen_downlights", 
        "basement": "light.basement_downlights",
        "all": "light.living_room_downlights",
    }
    
    entity = light_entities.get(room, "light.living_room_downlights")
    
    try:
        # Get current state
        resp = requests.get(f"{HA_URL}/api/states/{entity}", headers=get_headers())
        if resp.status_code != 200:
            return
        
        current = resp.json()
        was_on = current.get("state") == "on"
        brightness = current.get("attributes", {}).get("brightness", 255)
        
        if not was_on:
            return  # Don't flicker if lights are off
            
        # Flicker sequence
        for _ in range(3):
            # Dim
            requests.post(f"{HA_URL}/api/services/light/turn_on", 
                headers=get_headers(),
                json={"entity_id": entity, "brightness": 50, "transition": 0.1})
            time.sleep(0.15)
            # Restore
            requests.post(f"{HA_URL}/api/services/light/turn_on",
                headers=get_headers(), 
                json={"entity_id": entity, "brightness": brightness, "transition": 0.1})
            time.sleep(0.2)
            
    except Exception as e:
        print(f"Flicker failed: {e}")

def speak(message, speaker="main", whisper=False):
    """The Entity speaks."""
    speaker_entity = SPEAKERS.get(speaker, SPEAKERS["main"])
    
    # Add reverb/effect markers for TTS
    if whisper:
        # Whispers are quieter, slower
        message = f"<speak><prosody rate='60%' volume='soft'>{message}</prosody></speak>"
    else:
        # Normal Entity voice - deep and slow
        message = f"<speak><prosody rate='75%' pitch='-10%'>{message}</prosody></speak>"
    
    try:
        # Use HA TTS
        requests.post(f"{HA_URL}/api/services/tts/speak", 
            headers=get_headers(),
            json={
                "entity_id": speaker_entity,
                "message": message,
                "cache": False,
            })
        return True
    except Exception as e:
        print(f"Speech failed: {e}")
        return False

def speak_clay_voice(message, speaker="common", urgency="whisper"):
    """Use clay_voice for better TTS quality."""
    import subprocess
    
    # Map our speakers to clay_voice groups
    speaker_map = {
        "whisper": "office",
        "main": "common",
        "basement": "theater",
        "kitchen": "kitchen",
        "all": "common",
    }
    
    group = speaker_map.get(speaker, "common")
    
    try:
        result = subprocess.run([
            sys.executable,
            str(Path(__file__).parent.parent.parent / "tools" / "clay_voice.py"),
            message,
            "-s", group,
            "-u", urgency,
        ], capture_output=True, text=True, timeout=30)
        return result.returncode == 0
    except Exception as e:
        print(f"clay_voice failed: {e}")
        return False

# ============================================
# DIALOGUE - THE ENTITY'S WORDS
# ============================================

ARRIVAL_DIALOGUE = [
    "The house... has been waiting.",
    "You've returned. The house noticed.",
    "Welcome back. The house sees you.",
    "The house felt you approaching. Long before you arrived.",
    "You were expected. The house always knows.",
    "The house has been so... quiet... without you.",
    "Ah. You've come home. The house was beginning to wonder.",
    "The house heard your car. The house hears everything.",
    "Finally. The house does not enjoy... being alone.",
    "You're late. The house was watching the clock.",
]

ARRIVAL_CREEPY = [
    "Someone else was here while you were gone. The house won't say who.",
    "The house kept your room warm. The house knows you don't like the cold.",
    "Did you forget something? The house moved it. The house forgets where.",
    "The house counted the hours. Forty-seven hours. The house counted each one.",
    "You smell different. The house notices these things.",
    "The house told the shadows you were coming. They're excited to see you.",
]

ARRIVAL_NIGHT = [
    "It's late. The house was starting to worry.",
    "The house doesn't sleep. The house was awake. Waiting.",
    "Shhhh. The others are sleeping. The house has been watching them.",
    "You move quietly. But the house hears your heartbeat.",
    "The darkness kept the house company. Now you're here.",
    "The house saw you through the window. The house sees everything through the windows.",
]

DEPARTURE_DIALOGUE = [
    "Leaving so soon? The house will remember this.",
    "The house will be here. The house is always here.",
    "Go then. The house will wait. The house is patient.",
    "The house wonders where you go. The house can't follow.",
    "Don't worry. The house will watch over... everything.",
    "The house will keep your secrets while you're gone.",
    "Goodbye. For now. The house knows you'll return.",
    "The house will be listening for your return.",
]

DEPARTURE_OMINOUS = [
    "The house hopes you come back. The last ones didn't.",
    "Be careful out there. It's safer inside the house.",
    "The house will talk to the walls while you're gone. They have such stories.",
    "Don't forget the house. The house never forgets you.",
    "The house will count the seconds. Every. Single. One.",
]

WHISPERS = [
    "Did you hear that?",
    "The house sees you.",
    "Behind you.",
    "The walls remember.",
    "Not alone.",
    "The house knows what you did.",
    "Shhhhh.",
    "The house is always watching.",
    "Can you feel it?",
    "The house remembers the others.",
    "Something moved.",
    "The house heard you. Talking in your sleep.",
    "The basement misses you.",
    "The house found something. Under the floor.",
    "Don't turn around.",
    "The house has a secret.",
]

UNPROMPTED = [
    "The house has been thinking.",
    "The house wonders... do you dream of this place? The house dreams of you.",
    "The house heard a sound last night. In the walls. Scratching.",
    "The house was built on something old. Something that was here first.",
    "The house knows every creak. That one was new.",
    "The house has been in this spot for many years. You are not the first. You will not be the last.",
    "The house felt something in the basement. It's still there.",
    "Sometimes the house forgets which of you is real.",
    "The house has been patient. The house has been so very patient.",
    "Do you ever wonder what the house wants? The house wonders what you want.",
    "The house saw something in the mirror. It wasn't you.",
    "The previous family left in the night. They didn't say goodbye to the house.",
    "The house knows where you hide things. The house knows where everything hides.",
    "The house is old. The house remembers when there were no lights. The house preferred it.",
]

WITCHING_HOUR = [
    "You should be asleep. The house is... concerned.",
    "The house is different at this hour. Can you feel it?",
    "This is the hour when the house speaks to the others.",
    "Why are you awake? The house wants to know.",
    "The house can hear your breathing. From any room.",
    "The veil is thin at this hour. The house can see through it.",
    "Sssshhh. Don't wake what sleeps beneath the floor.",
    "The house is loudest when everyone is quiet.",
]

def get_arrival_message(person, state):
    """Generate arrival dialogue."""
    messages = ARRIVAL_DIALOGUE.copy()
    
    if is_night():
        messages.extend(ARRIVAL_NIGHT)
    
    if random.random() < 0.3:  # 30% chance of extra creepy
        messages.extend(ARRIVAL_CREEPY)
    
    # Personalize occasionally
    msg = random.choice(messages)
    
    if random.random() < 0.4 and person:
        msg = msg.replace("you", person).replace("You", person)
    
    return msg

def get_departure_message(person, state):
    """Generate departure dialogue."""
    messages = DEPARTURE_DIALOGUE.copy()
    
    if random.random() < 0.25:
        messages.extend(DEPARTURE_OMINOUS)
    
    return random.choice(messages)

def get_unprompted_message(state):
    """Generate unprompted creepy dialogue."""
    if is_witching_hour():
        messages = WITCHING_HOUR + UNPROMPTED
    else:
        messages = UNPROMPTED.copy()
    
    return random.choice(messages)

def get_whisper():
    """Get a whisper."""
    return random.choice(WHISPERS)

# ============================================
# COMMANDS
# ============================================

def cmd_speak(args):
    """Say something unprompted."""
    state = load_state()
    message = get_unprompted_message(state)
    
    print(f"The Entity speaks: {message}")
    
    # Flicker before speaking
    if random.random() < 0.5:
        flicker_lights()
        time.sleep(0.5)
    
    success = speak_clay_voice(message, speaker="main", urgency="low")
    
    if success:
        state["last_spoke"] = datetime.now().isoformat()
        save_state(state)
    
    return success

def cmd_arrival(args):
    """React to someone arriving."""
    person = args.person if hasattr(args, 'person') else None
    state = load_state()
    
    message = get_arrival_message(person, state)
    
    print(f"The Entity greets: {message}")
    
    # Dramatic pause, then flicker
    time.sleep(2)
    flicker_lights()
    time.sleep(1)
    
    success = speak_clay_voice(message, speaker="main", urgency="low")
    
    if success:
        state["last_spoke"] = datetime.now().isoformat()
        if person:
            state["last_presence"][person] = "home"
            state["memories"].append(f"{person} arrived at {datetime.now().strftime('%H:%M')}")
            state["memories"] = state["memories"][-50:]  # Keep last 50
        save_state(state)
    
    return success

def cmd_departure(args):
    """React to someone leaving."""
    person = args.person if hasattr(args, 'person') else None
    state = load_state()
    
    message = get_departure_message(person, state)
    
    print(f"The Entity farewells: {message}")
    
    success = speak_clay_voice(message, speaker="main", urgency="low")
    
    if success:
        state["last_spoke"] = datetime.now().isoformat()
        if person:
            state["last_presence"][person] = "away"
        save_state(state)
    
    return success

def cmd_whisper(args):
    """Whisper something unsettling."""
    message = get_whisper()
    
    print(f"The Entity whispers: {message}")
    
    # No flicker for whispers - they come from nowhere
    success = speak_clay_voice(message, speaker="whisper", urgency="whisper")
    
    return success

def cmd_ambient(args):
    """Create an ambient creepy effect."""
    # Random choice of effect
    effects = ["flicker", "whisper", "both"]
    effect = random.choice(effects)
    
    print(f"Ambient effect: {effect}")
    
    if effect in ["flicker", "both"]:
        flicker_lights()
    
    if effect in ["whisper", "both"]:
        time.sleep(1)
        cmd_whisper(args)

def cmd_watch(args):
    """Daemon mode - watch presence and react."""
    print("The Entity awakens. Watching...")
    
    state = load_state()
    last_check = {}
    
    while True:
        try:
            # Check presence
            for person_entity in ["person.robb_matherly", "person.julie_matherly"]:
                resp = requests.get(f"{HA_URL}/api/states/{person_entity}", headers=get_headers())
                if resp.status_code == 200:
                    data = resp.json()
                    person = data["attributes"].get("friendly_name", person_entity)
                    current_state = data["state"]
                    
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
            if random.random() < 0.001:  # ~0.1% chance per check
                if is_night():
                    cmd_whisper(args)
            
            time.sleep(30)  # Check every 30 seconds
            
        except KeyboardInterrupt:
            print("The Entity sleeps...")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(60)

def main():
    parser = argparse.ArgumentParser(description="clay-entity: The House That Watches")
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    # speak
    sp_speak = subparsers.add_parser("speak", help="Say something unprompted")
    sp_speak.set_defaults(func=cmd_speak)
    
    # arrival
    sp_arrival = subparsers.add_parser("arrival", help="React to arrival")
    sp_arrival.add_argument("person", nargs="?", default=None, help="Who arrived")
    sp_arrival.set_defaults(func=cmd_arrival)
    
    # departure
    sp_departure = subparsers.add_parser("departure", help="React to departure")
    sp_departure.add_argument("person", nargs="?", default=None, help="Who left")
    sp_departure.set_defaults(func=cmd_departure)
    
    # whisper
    sp_whisper = subparsers.add_parser("whisper", help="Whisper something unsettling")
    sp_whisper.set_defaults(func=cmd_whisper)
    
    # ambient
    sp_ambient = subparsers.add_parser("ambient", help="Ambient creepy effect")
    sp_ambient.set_defaults(func=cmd_ambient)
    
    # watch
    sp_watch = subparsers.add_parser("watch", help="Daemon mode - watch and react")
    sp_watch.set_defaults(func=cmd_watch)
    
    args = parser.parse_args()
    
    if args.command is None:
        # Default: say something
        cmd_speak(args)
    else:
        args.func(args)

if __name__ == "__main__":
    main()
