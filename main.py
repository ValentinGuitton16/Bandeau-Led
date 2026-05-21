import socket
import time
import json
import machine
import neopixel
import uasyncio
import config
import wifi
import animations
from sinricpro import SinricPro
from sinricpro.devices.sinricpro_light import SinricProLight

# Correctif pour un bug d'initialisation et de typo du SDK Sinric Pro officiel
try:
    SinricProLight.send_color_temperature_event_callback = SinricProLight.set_send_color_temperature_event_callback
except AttributeError:
    pass

# --- CALLBACKS SINRIC PRO (GOOGLE HOME) ---

async def on_power_state_callback(device_id: str, state) -> bool:
    print(f"SinricPro commande power: {state}")
    is_on = (state == "On" or state is True)
    if is_on:
        config.state["mode"] = "couleur"
        # Si la couleur était éteinte, on met du blanc par défaut
        if config.state["color"] == [0, 0, 0]:
            config.state["color"] = [255, 255, 255]
    else:
        config.state["mode"] = "eteint"
    config.save_state()
    return True

async def on_brightness_callback(device_id: str, brightness: int) -> bool:
    print(f"SinricPro commande luminosite: {brightness}")
    config.state["brightness"] = brightness
    config.save_state()
    return True

async def on_color_callback(device_id: str, color: dict) -> bool:
    r = color.get('r', 255)
    g = color.get('g', 255)
    b = color.get('b', 255)
    print(f"SinricPro commande couleur: R={r}, G={g}, B={b}")
    config.state["color"] = [r, g, b]
    config.state["mode"] = "couleur"
    config.save_state()
    return True

async def on_color_temperature_callback(device_id: str, color_temperature: int) -> bool:
    print(f"SinricPro commande temperature couleur: {color_temperature}K")
    # Pour un ruban de LEDs RGB simple, on passe en blanc pur
    config.state["color"] = [255, 255, 255]
    config.state["mode"] = "couleur"
    config.save_state()
    return True

async def on_increase_color_temperature_callback(device_id: str, value) -> bool:
    print("SinricPro commande augmenter temperature couleur")
    config.state["color"] = [255, 255, 255]
    config.state["mode"] = "couleur"
    config.save_state()
    return True

async def on_decrease_color_temperature_callback(device_id: str, value) -> bool:
    print("SinricPro commande diminuer temperature couleur")
    config.state["color"] = [255, 255, 255]
    config.state["mode"] = "couleur"
    config.save_state()
    return True

async def on_set_mode_callback(device_id: str, mode: str) -> bool:
    print(f"SinricPro commande mode: {mode}")
    mode_propre = mode.strip().lower()
    modes_valides = ['eteint', 'couleur', 'degrade', 'arcenciel', 'rave', 'auto', 'respiration', 'meteore', 'stroboscope', 'luminosite']
    if mode_propre in modes_valides:
        config.state["mode"] = mode_propre
        config.save_state()
        print(f"Mode mis à jour via SinricPro: {mode_propre}")
        return True
    return False

# --- TÂCHES ASYNCHRONES ---

async def web_server_task(s):
    print("Tâche Serveur Web démarrée...")
    while True:
        try:
            conn, addr = s.accept()
            conn.settimeout(1.0)
            request = conn.recv(1024).decode('utf-8')
            if not request:
                conn.close()
                continue
                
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
                    if "brightness" in data: config.state["brightness"] = int(data["brightness"])
                    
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
            # Pas de connexion entrante, on laisse la main aux autres coroutines
            await uasyncio.sleep_ms(20)
        except Exception as e:
            print("Erreur serveur web:", e)
            await uasyncio.sleep_ms(20)

async def animations_task():
    print("Tâche Animations démarrée...")
    compteurArcEnCiel = 0.0
    last_frame_time = time.ticks_ms()
    
    while True:
        current_time = time.ticks_ms()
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
            
        # On dort un minimum pour laisser tourner les tâches réseau
        await uasyncio.sleep_ms(5)

async def wifi_monitor_task():
    print("Tâche Moniteur Wi-Fi démarrée...")
    import network
    wlan = network.WLAN(network.STA_IF)
    
    while True:
        if not wlan.isconnected():
            print("\n[Wi-Fi] Connexion perdue ou absente. Tentative de reconnexion...")
            wlan.active(True)
            wlan.connect(wifi.WIFI_SSID, wifi.WIFI_PASSWORD)
            
            # On attend jusqu'à 10 secondes pour voir si ça se connecte
            for _ in range(10):
                if wlan.isconnected():
                    print('\n[Wi-Fi] Reconnecté! Nouvelle IP:', wlan.ifconfig()[0])
                    try:
                        import ntptime
                        ntptime.settime()
                        print("[Wi-Fi] Heure NTP synchronisée.")
                    except Exception:
                        pass
                    break
                await uasyncio.sleep(1)
                
        await uasyncio.sleep(5)  # Vérifie l'état toutes les 5 secondes

async def main():
    # Charger la configuration sauvegardée
    config.load_state()
    
    # Connexion Wi-Fi
    ip = wifi.connect_wifi()
    if ip:
        print('Serveur Web disponible sur http://' + ip)
    else:
        print('Serveur Web en attente de connexion Wi-Fi...')
    
    # Configuration du socket serveur web (non-bloquant)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', 80))
    s.listen(5)
    s.setblocking(False)
    
    # Démarrage des tâches locales
    uasyncio.create_task(web_server_task(s))
    uasyncio.create_task(animations_task())
    uasyncio.create_task(wifi_monitor_task())
    
    # Connexion Sinric Pro (uniquement si configuré)
    if (config.SINRIC_APP_KEY != 'VOTRE_APP_KEY' and 
        config.SINRIC_APP_SECRET != 'VOTRE_APP_SECRET' and 
        config.SINRIC_LIGHT_ID != 'VOTRE_DEVICE_ID'):
        
        print("Initialisation de Sinric Pro...")
        sinricpro = SinricPro()
        sinricpro_light = SinricProLight(config.SINRIC_LIGHT_ID)
        
        # Interception de l'action custom "setSetting" non gérée par le SDK de base
        original_handle_request = sinricpro._handle_received_request
        async def custom_handle_request(message_dict, action):
            if action == "setSetting":
                try:
                    payload = message_dict['payload']
                    target_device_id = payload['deviceId']
                    val_dict = payload['value']
                    setting_id = val_dict.get('settingId')
                    val = val_dict.get('value')
                    print(f"SinricPro setting change: device={target_device_id}, setting={setting_id}, value={val}")
                    success = False
                    if setting_id == "id_animmode":
                        success = await on_set_mode_callback(target_device_id, val)
                    response = sinricpro._get_response_json(message_dict, success, val_dict)
                    sinricpro.publish_queue.put(response)
                    return
                except Exception as e:
                    print(f"Erreur handle setSetting: {e}")
            elif action == "setMode":
                try:
                    payload = message_dict['payload']
                    target_device_id = payload['deviceId']
                    val_dict = payload['value']
                    mode_val = val_dict.get('mode', '')
                    print(f"SinricPro commande vocale mode: device={target_device_id}, mode={mode_val}")
                    
                    success = await on_set_mode_callback(target_device_id, mode_val)
                    
                    response = sinricpro._get_response_json(message_dict, success, val_dict)
                    sinricpro.publish_queue.put(response)
                    return
                except Exception as e:
                    print(f"Erreur handle setMode: {e}")
            await original_handle_request(message_dict, action)
        sinricpro._handle_received_request = custom_handle_request
        
        # Enregistrement des callbacks
        sinricpro_light.on_power_state(on_power_state_callback)
        sinricpro_light.on_brightness(on_brightness_callback)
        sinricpro_light.on_color(on_color_callback)
        sinricpro_light.on_color_temperature(on_color_temperature_callback)
        sinricpro_light.on_increase_color_temperature(on_increase_color_temperature_callback)
        sinricpro_light.on_decrease_color_temperature(on_decrease_color_temperature_callback)
        
        sinricpro.add_device(sinricpro_light)
        
        # Démarre la connexion websocket asynchrone en arrière-plan
        sinricpro.start(config.SINRIC_APP_KEY, config.SINRIC_APP_SECRET, enable_log=True)
        print("Sinric Pro démarré !")
    else:
        print("Sinric Pro non configuré (identifiants par défaut).")
        
    # Boucle principale infinie pour maintenir uasyncio actif
    while True:
        await uasyncio.sleep(1)

if __name__ == '__main__':
    try:
        uasyncio.run(main())
    except KeyboardInterrupt:
        print("Programme arrêté.")
