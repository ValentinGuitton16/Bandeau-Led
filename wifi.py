import network
import time
import config

try:
    import ntptime
except:
    pass

WIFI_SSID = 'S24 Ultra de Valentin'
WIFI_PASSWORD = 'connexiondeval'

def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print('Connexion au réseau Wi-Fi...')
        wlan.connect(WIFI_SSID, WIFI_PASSWORD)
        while not wlan.isconnected():
            time.sleep(0.5)
            print('.', end='')
    ip = wlan.ifconfig()[0]
    print('\nConnecté! Adresse IP:', ip)
    try:
        ntptime.settime()
        print("Heure synchronisée via NTP (UTC)")
    except Exception as e:
        print("Impossible de synchroniser l'heure NTP", e)
    return ip

def get_local_time():
    t = time.time() + config.UTC_OFFSET
    return time.localtime(t)
