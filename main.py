import socket
import time
import json
import machine
import neopixel
import config
import wifi
import animations

# Charger la configuration sauvegardée au démarrage
config.load_state()

def run_server():
    ip = wifi.connect_wifi()
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', 80))
    s.listen(5)
    s.setblocking(False)
    
    print('Serveur Web démarré sur http://' + ip)
    
    compteurArcEnCiel = 0.0
    last_frame_time = time.ticks_ms()
    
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
