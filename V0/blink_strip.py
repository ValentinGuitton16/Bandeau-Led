import machine
import neopixel
import time

# Configuration
PIN_LED = 13
NUM_LEDS = 20

# Initialisation du bandeau
np = neopixel.NeoPixel(machine.Pin(PIN_LED), NUM_LEDS)

print("Clignotement du bandeau LED démarré... (Ctrl+C pour arrêter)")

while True:
    # Allumer toutes les LEDs en blanc
    for i in range(NUM_LEDS):
        np[i] = (255, 255, 255)
    np.write()
    time.sleep(0.5)
    
    # Éteindre toutes les LEDs
    for i in range(NUM_LEDS):
        np[i] = (0, 0, 0)
    np.write()
    time.sleep(0.5)
