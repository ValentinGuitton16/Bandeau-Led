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
    "multicolore": False,
    "brightness": 100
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

# Configuration Sinric Pro pour Google Home
SINRIC_APP_KEY = '6a0cd8a4c93c9fd0e0f75d48'
SINRIC_APP_SECRET = 'ebc4aa65-a2e2-45af-a954-6a138d301d2c-8dbda31e-d86f-4b63-9e6f-7548f320dbe8'
SINRIC_LIGHT_ID = 'e20c19bb-ac3e-40b0-a436-f582b4604a00'
