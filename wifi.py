import network
import time
import config

try:
    import ntptime
except:
    pass

WIFI_SSID = 'S24 Ultra de Valentin'
WIFI_PASSWORD = 'connexiondeval'

def connect_wifi(timeout=15):
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print('Connexion au réseau Wi-Fi...')
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        start_time = time.time()
        while not wlan.isconnected() and time.time() - start_time < timeout:
            time.sleep(0.5)
            print('.', end='')
            
    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        print('\nConnecté! Adresse IP:', ip)
        try:
            ntptime.settime()
            print("Heure synchronisée via NTP (UTC)")
        except Exception as e:
            print("Impossible de synchroniser l'heure NTP", e)
        return ip
    else:
        print('\nÉchec Wi-Fi au démarrage. Reconnexion en arrière-plan.')
        return None

def get_local_time():
    t = time.time() + config.UTC_OFFSET
    return time.localtime(t)
