import machine, neopixel
import json

PIN_LED = 13
NUM_LEDS = 20
np = neopixel.NeoPixel(machine.Pin(PIN_LED), NUM_LEDS)

PIN_LDR = 34
adc = None
try:
    adc = machine.ADC(machine.Pin(PIN_LDR))
    adc.atten(machine.ADC.ATTN_11DB)
except Exception as e:
    print("Erreur initialisation ADC:", e)

state = {
    "mode": "eteint",
    "num_leds": NUM_LEDS,
    "color": [255, 0, 0],
    "gradient": [[0, 0, 255], [255, 0, 0]],
    "vitesse": 50,
    "programmations": [],
    "multicolore": False
}

UTC_OFFSET = 7200 # UTC+2 (Heure d'été France)

def load_state():
    global np
    try:
        with open('config.json', 'r') as f:
            saved = json.load(f)
            for k, v in saved.items():
                if k != "programmations":
                    state[k] = v
            # Re-init np si num_leds a changé
            np = neopixel.NeoPixel(machine.Pin(PIN_LED), state["num_leds"])
    except Exception as e:
        print("Pas de fichier config.json:", e)
    
    try:
        with open('programmations.json', 'r') as f:
            state["programmations"] = json.load(f)
    except Exception as e:
        print("Pas de fichier programmations.json:", e)

def save_state():
    try:
        config_to_save = {k: v for k, v in state.items() if k != "programmations"}
        with open('config.json', 'w') as f:
            json.dump(config_to_save, f)
    except Exception as e:
        print("Erreur sauvegarde config:", e)

    try:
        with open('programmations.json', 'w') as f:
            json.dump(state["programmations"], f)
    except Exception as e:
        print("Erreur sauvegarde programmations:", e)

# Configuration Adafruit IO pour Google Home
ADAFRUIT_USERNAME = 'valenting'
ADAFRUIT_KEY = 'aio_cBtn06Yy6qDKd66xgHrI5Phem5wZ'
ADAFRUIT_FEED = 'ruban-led'
