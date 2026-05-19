import socket
import time
import json
import machine
import neopixel
import config
import wifi
import animations
from umqtt.simple import MQTTClient

# --- CONFIGURATION ET GESTION MQTT (GOOGLE HOME) ---
mqtt_client = None
last_mqtt_check = 0
last_mqtt_ping = 0
mqtt_subscribed_topic = None

def mqtt_callback(topic, msg):
    try:
        cmd = msg.decode('utf-8').strip().lower()
        print("MQTT commande recue:", cmd)
        
        couleurs = {
            "rouge": [255, 0, 0],
            "vert": [0, 255, 0],
            "bleu": [0, 0, 255],
            "blanc": [255, 255, 255],
            "jaune": [255, 255, 0],
            "orange": [255, 127, 0],
            "violet": [128, 0, 128],
            "rose": [255, 192, 203],
            "cyan": [0, 255, 255],
            "magenta": [255, 0, 255]
        }
        
        modes_valides = ['eteint', 'couleur', 'degrade', 'arcenciel', 'rave', 'auto', 'respiration', 'meteore', 'stroboscope', 'luminosite']
        if cmd in modes_valides:
            config.state["mode"] = cmd
            config.save_state()
            print("Mode mis a jour via MQTT:", cmd)
        elif cmd in couleurs:
            config.state["color"] = couleurs[cmd]
            config.state["mode"] = "couleur"
            config.save_state()
            print("Couleur et mode mis a jour via MQTT:", cmd, couleurs[cmd])
    except Exception as e:
        print("Erreur callback MQTT:", e)

def init_mqtt():
    global mqtt_client, mqtt_subscribed_topic
    if config.ADAFRUIT_USERNAME == 'VOTRE_NOM_UTILISATEUR' or config.ADAFRUIT_KEY == 'VOTRE_CLE_ACTIVE_IO':
        print("MQTT non configure (Nom d'utilisateur ou Cle active par defaut).")
        return False
    try:
        client_id = "esp32_leds_" + str(int(time.time()))
        mqtt_client = MQTTClient(
            client_id=client_id,
            server="io.adafruit.com",
            port=1883,
            user=config.ADAFRUIT_USERNAME,
            password=config.ADAFRUIT_KEY,
            keepalive=60
        )
        mqtt_client.set_callback(mqtt_callback)
        mqtt_client.connect()
        mqtt_subscribed_topic = config.ADAFRUIT_USERNAME + "/feeds/" + config.ADAFRUIT_FEED
        mqtt_client.subscribe(mqtt_subscribed_topic)
        print("Connecte au broker MQTT d'Adafruit IO et abonne a", mqtt_subscribed_topic)
        return True
    except Exception as e:
        print("Erreur connexion MQTT:", e)
        mqtt_client = None
        return False

# Charger la configuration sauvegardee au demarrage
config.load_state()

def run_server():
    global mqtt_client, last_mqtt_check, last_mqtt_ping
    ip = wifi.connect_wifi()
    
    # Premier essai de connexion MQTT au demarrage
    init_mqtt()
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', 80))
    s.listen(5)
    s.setblocking(False)
    
    print('Serveur Web demarre sur http://' + ip)
    
    compteurArcEnCiel = 0.0
    last_frame_time = time.ticks_ms()
    last_mqtt_check = time.ticks_ms()
    last_mqtt_ping = time.ticks_ms()
    
    while True:
        try:
            conn, addr = s.accept()
            conn.settimeout(1.0)
            request = conn.recv(1024).decode('utf-8')
            
            if 'GET /api/etat' in request:
                response_data = dict(config.state)
                val_percent = 0
                if config.adc is not None:
                    try:
                        val_percent = int((config.adc.read() / 4095.0) * 100)
                    except:
                        pass
                response_data["lux"] = val_percent
                conn.send('HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n' + json.dumps(response_data))
            elif 'POST /api/etat' in request:
                try:
                    body_start = request.find('\r\n\r\n') + 4
                    body = request[body_start:]
                    data = json.loads(body)
                    
                    if "mode" in data: config.state["mode"] = data["mode"]
                    if "nombreDeLeds" in data: 
                        new_num = int(data["nombreDeLeds"])
                        if new_num != config.state["num_leds"]:
                            config.state["num_leds"] = new_num
                            config.np = neopixel.NeoPixel(machine.Pin(config.PIN_LED), config.state["num_leds"])
                    if "couleurUnique" in data: config.state["color"] = data["couleurUnique"]
                    if "listeCouleursDegrade" in data: config.state["gradient"] = data["listeCouleursDegrade"]
                    if "vitesse" in data: config.state["vitesse"] = int(data["vitesse"])
                    if "programmations" in data: config.state["programmations"] = data["programmations"]
                    if "multicolore" in data: config.state["multicolore"] = data["multicolore"]
                    
                    config.save_state() 
                    conn.send('HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\n\r\n{"status":"ok"}')
                except Exception as e:
                    print("Erreur JSON:", e)
                    conn.send('HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n')
            else:
                conn.send('HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n')
                try:
                    with open('index.html', 'r', encoding='utf-8') as f:
                        while True:
                            chunk = f.read(512)
                            if not chunk:
                                break
                            conn.sendall(chunk.encode('utf-8'))
                except Exception as e:
                    print("Erreur fichier index.html:", e)
                    conn.sendall(b"Erreur: Fichier index.html introuvable. Veuillez le televerser.")
                
            conn.close()
        except OSError:
            pass
            
        current_time = time.ticks_ms()
        
        # Gestion MQTT (toutes les 1 seconde)
        global mqtt_client, last_mqtt_check, last_mqtt_ping
        if mqtt_client is not None and time.ticks_diff(current_time, last_mqtt_check) >= 1000:
            last_mqtt_check = current_time
            try:
                mqtt_client.check_msg()
            except Exception as e:
                print("Lien MQTT perdu, tentative de reconnexion...", e)
                mqtt_client = None
                
        # Ping MQTT (toutes les 30 secondes pour maintenir la connexion active)
        if mqtt_client is not None and time.ticks_diff(current_time, last_mqtt_ping) >= 30000:
            last_mqtt_ping = current_time
            try:
                mqtt_client.ping()
            except Exception as e:
                print("Erreur Ping MQTT:", e)
                mqtt_client = None

        # Reconnexion MQTT automatique (toutes les 15 secondes)
        if mqtt_client is None and config.ADAFRUIT_USERNAME != 'VOTRE_NOM_UTILISATEUR' and time.ticks_diff(current_time, last_mqtt_check) >= 15000:
            last_mqtt_check = current_time
            print("Tentative de reconnexion MQTT...")
            init_mqtt()

        vitesse = int(config.state.get("vitesse", 50))
        mode = config.state["mode"]
        
        delaiProchainFrame = 50
        if mode == "arcenciel":
            delaiProchainFrame = max(10, int(60 - (vitesse / 2)))
        elif mode == "rave":
            delaiProchainFrame = max(5, int(50 - (vitesse / 2)))
        elif mode == "respiration":
            delaiProchainFrame = 30
        elif mode == "meteore":
            delaiProchainFrame = max(10, int(40 - (vitesse / 3)))
        elif mode == "stroboscope":
            delaiProchainFrame = max(20, 200 - int(vitesse * 1.8))
        elif mode == "luminosite":
            delaiProchainFrame = 100
        elif mode == "auto":
            delaiProchainFrame = 1000 
            
        if time.ticks_diff(current_time, last_frame_time) >= delaiProchainFrame:
            animations.update_leds(compteurArcEnCiel, current_time)
            
            pas = 0.2 + (vitesse / 100.0) * 8
            compteurArcEnCiel = (compteurArcEnCiel + pas)
            if compteurArcEnCiel >= 256:
                compteurArcEnCiel -= 256
            
            last_frame_time = current_time
            
        time.sleep_ms(1)

if __name__ == '__main__':
    run_server()
