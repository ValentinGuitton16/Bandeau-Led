import json
import math
import socket
import time

import machine
import network
import uasyncio
import urandom

# --- OPTIMISATION MATÉRIELLE ---
# On force le CPU de l'ESP32 à tourner à 240 MHz pour stabiliser les signaux temporels
machine.freq(240000000)

# --- CONFIGURATION ---
WIFI_SSID = "Freebox-78B57A"
WIFI_PASSWORD = "4m724q2hdxqkm9c2qz395c"
PIN_LED = 13
NUM_LEDS = 20  # Nombre de pixels physiques configurés

# --- ETAT GLOBAL ---
state = {
    "mode": "eteint",
    "num_leds": NUM_LEDS,
    "color": [0, 255, 0],  # Initialisé en VERT pour tester l'affichage d'une autre couleur
    "gradient": [[0, 0, 255], [255, 0, 0]],
    "vitesse": 50,
    "programmations": [],
    "multicolore": False,
    "brightness": 100,
}

# Configuration de la broche matérielle
broche_pixel = machine.Pin(PIN_LED, machine.Pin.OUT)

# Buffer de données brut (3 octets par pixel : R, G, B)
buffer_leds = bytearray(state["num_leds"] * 3)

# Ajustement fin des timings WS2811 à 240MHz (en nanosecondes : T0H, T0L, T1H, T1L)
TIMINGS_WS2811 = (320, 880, 640, 560)

def envoyer_signal_ws2811():
    """ Transmet le buffer avec l'exactitude d'horloge requise par le WS2811 """
    machine.bitstream(broche_pixel, 0, TIMINGS_WS2811, buffer_leds)

def rafraichir_leds():
    """ Applique la luminosité globale et pousse le flux vers le ruban """
    f = state["brightness"] / 100.0
    
    for i in range(state["num_leds"]):
        idx = i * 3
        r = buffer_leds[idx]
        g = buffer_leds[idx + 1]
        b = buffer_leds[idx + 2]
        
        # Application du facteur d'intensité lumineuse
        buffer_leds[idx] = int(r * f)
        buffer_leds[idx + 1] = int(g * f)
        buffer_leds[idx + 2] = int(b * f)
        
    envoyer_signal_ws2811()

def fixer_pixel(index, r, g, b):
    """ Modifie la couleur d'un pixel dans le buffer de travail """
    if 0 <= index < state["num_leds"]:
        idx = index * 3
        buffer_leds[idx] = r
        buffer_leds[idx + 1] = g
        buffer_leds[idx + 2] = b

def recuperer_pixel(index):
    """ Extrait la couleur actuelle d'un pixel du buffer """
    if 0 <= index < state["num_leds"]:
        idx = index * 3
        return (buffer_leds[idx], buffer_leds[idx + 1], buffer_leds[idx + 2])
    return (0, 0, 0)


def load_state():
    global buffer_leds
    try:
        with open("config.json", "r") as f:
            state.update(json.load(f))
            state["num_leds"] = NUM_LEDS
            buffer_leds = bytearray(state["num_leds"] * 3)
    except:
        pass


def save_state():
    try:
        with open("config.json", "w") as f:
            json.dump(state, f)
    except:
        pass


# --- ANIMATIONS ---
def wheel(pos):
    pos = 255 - (pos & 255)
    if pos < 85:
        return (255 - pos * 3, 0, pos * 3)
    if pos < 170:
        return (0, (pos - 85) * 3, 255 - (pos - 85) * 3)
    return ((pos - 170) * 3, 255 - (pos - 170) * 3, 0)


def update_leds(cnt, ticks):
    global meteore_pos
    m = state["mode"]
    v = state["vitesse"]
    n = state["num_leds"]
    c = state["color"]

    if m == "eteint":
        for i in range(n):
            fixer_pixel(i, 0, 0, 0)
    elif m == "couleur":
        for i in range(n):
            fixer_pixel(i, c[0], c[1], c[2])
    elif m == "degrade":
        g = state["gradient"]
        nombreCouleurs = len(g)
        segments = nombreCouleurs - 1
        if segments < 1:
            segments = 1
        lps = (n - 1) / segments
        for i in range(n):
            idxSeg = min(int(i // lps), segments - 1)
            ratio = (i - (idxSeg * lps)) / lps if lps > 0 else 0
            c1, c2 = g[idxSeg], g[idxSeg + 1] if idxSeg + 1 < len(g) else g[idxSeg]
            couleur_calculee = [int(c1[j] + (c2[j] - c1[j]) * ratio) for j in range(3)]
            fixer_pixel(i, couleur_calculee[0], couleur_calculee[1], couleur_calculee[2])
    elif m == "arcenciel":
        for i in range(n):
            idx = int(i * 256 / n + cnt) & 255
            r, g, b = wheel(idx)
            fixer_pixel(i, r, g, b)
    elif m == "respiration":
        bri = (math.sin(ticks * (0.0005 + v / 100000.0 * 3)) + 1) / 2
        base = wheel(int(ticks / 100) & 255) if state["multicolore"] else c
        for i in range(n):
            fixer_pixel(i, int(base[0] * bri), int(base[1] * bri), int(base[2] * bri))
    elif m == "meteore":
        meteore_pos = (meteore_pos + 0.1 + v / 100.0 * 1.5) % n
        for i in range(n):
            r, g, b = recuperer_pixel(i)
            fixer_pixel(i, int(r * 0.7), int(g * 0.7), int(b * 0.7))
        head = int(meteore_pos)
        if head < n:
            r, g, b = wheel(int(cnt)) if state["multicolore"] else tuple(c)
            fixer_pixel(head, r, g, b)
    elif m == "stroboscope":
        delai = max(20, 200 - int(v * 1.8))
        if (ticks // delai) % 2 == 0:
            color = wheel(int(ticks / 500) & 255) if state["multicolore"] else tuple(c)
            for i in range(n):
                fixer_pixel(i, color[0], color[1], color[2])
        else:
            for i in range(n):
                fixer_pixel(i, 0, 0, 0)
    elif m == "rave":
        if urandom.getrandbits(8) / 255.0 > (0.8 - v / 200):
            fixer_pixel(urandom.getrandbits(16) % n, 0, 0, 0)
        pixel_hasard = urandom.getrandbits(16) % n
        r, g, b = wheel(urandom.getrandbits(8))
        fixer_pixel(pixel_hasard, r, g, b)

    rafraichir_leds()


# --- L'INTERFACE HTML ---
HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Contrôle Bandeau LED</title>
    <style>
        body { font-family: 'Segoe UI', sans-serif; text-align: center; background: linear-gradient(135deg, #0f0c29, #302b63, #24243e); color: #fff; padding: 20px; margin: 0; min-height: 100vh; }
        .zone-interface-web { background: rgba(255, 255, 255, 0.05); padding: 25px; border-radius: 15px; border: 1px solid rgba(255, 255, 255, 0.1); box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3); backdrop-filter: blur(12px); max-width: 1000px; margin: auto; }
        .config-block { background: rgba(0,0,0,0.3); padding: 15px; border-radius: 12px; border: 1px solid rgba(255,255,255,0.05); margin-bottom: 20px; }
        .grille-modes { display: flex; flex-wrap: wrap; gap: 20px; justify-content: center; margin-top: 25px; }
        .tuile-mode { background: rgba(0, 0, 0, 0.3); border: 1px solid rgba(255, 255, 255, 0.1); border-radius: 16px; padding: 20px 15px; width: 155px; min-height: 175px; display: flex; flex-direction: column; align-items: center; justify-content: space-around; transition: 0.3s; cursor: pointer; box-sizing: border-box; }
        .tuile-mode.actif { border-color: #ec4899; background: rgba(236, 72, 153, 0.1); box-shadow: 0 0 20px rgba(236, 72, 153, 0.3); transform: scale(1.02); }
        .tuile-icone { font-size: 3em; }
        .btn-plus { background: linear-gradient(45deg, #10b981, #34d399); color: white; border: none; border-radius: 8px; padding: 8px 15px; font-weight: bold; cursor: pointer; }
        .btn-moins { background: linear-gradient(45deg, #ef4444, #f87171); color: white; border: none; border-radius: 8px; padding: 5px 12px; font-weight: bold; cursor: pointer; }
        .palette-item { display: flex; align-items: center; gap: 10px; margin-bottom: 5px; }
        .mini-palette { width: 40px; height: 40px; cursor: pointer; border: none; border-radius: 8px; background: none; }
        .switch { position: relative; display: inline-block; width: 46px; height: 26px; }
        .switch input { opacity: 0; width: 0; height: 0; }
        .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background-color: rgba(0, 0, 0, 0.5); border: 1px solid rgba(255, 255, 255, 0.2); transition: .4s; border-radius: 34px; }
        .slider:before { position: absolute; content: ""; height: 18px; width: 18px; left: 3px; bottom: 3px; background-color: #fff; transition: .4s; border-radius: 50%; }
        input:checked + .slider { background: linear-gradient(90deg, #8b5cf6, #ec4899); border-color: transparent; }
        input:checked + .slider:before { transform: translateX(20px); }
        input[type=range] { -webkit-appearance: none; width: 100%; max-width: 200px; background: transparent; }
        input[type=range]::-webkit-slider-runnable-track { height: 6px; background: rgba(255, 255, 255, 0.2); border-radius: 3px; }
        input[type=range]::-webkit-slider-thumb { -webkit-appearance: none; height: 20px; width: 20px; border-radius: 50%; background: #ec4899; margin-top: -8px; }
        input[type="color"] { border: none; padding: 0; background: none; overflow: hidden; }
        input[type="color"]::-webkit-color-swatch-wrapper { padding: 0; }
        input[type="color"]::-webkit-color-swatch { border: none; border-radius: 6px; }
    </style>
    </head>
    <body>
    <div class="zone-interface-web">
        <h2>Contrôle du Ruban LED WS2811</h2>
        <div class="config-block">
            <div style="display: flex; flex-wrap: wrap; justify-content: space-around; gap: 15px;">
                <div>Vitesse: <input type="range" id="vitesse-slider" onchange="envoyer()"> <span id="aff-v">50%</span></div>
                <div>Luminosité: <input type="range" id="bri-slider" onchange="envoyer()"> <span id="aff-b">100%</span></div>
                <div>Multicolore: <label class="switch"><input type="checkbox" id="cb-mc" onchange="envoyer()"><span class="slider"></span></label></div>
                <div>Couleur: <input type="color" id="c-unique" onchange="envoyer()" style="width:50px; height:35px; cursor:pointer;"></div>
            </div>
        </div>
        <div class="grille-modes">
            <div class="tuile-mode" id="t-eteint" onclick="setM('eteint')"><h3>Éteint</h3><div class="tuile-icone">🌑</div></div>
            <div class="tuile-mode" id="t-couleur" onclick="setM('couleur')"><h3>Fixe</h3><div class="tuile-icone">🎨</div></div>
            <div class="tuile-mode" id="t-degrade" onclick="setM('degrade')" style="width: auto; min-width: 160px;">
                <h3>Dégradé</h3>
                <div id="zone-degrade" style="margin: 10px 0;"></div>
                <button class="btn-plus" onclick="addC(); event.stopPropagation();">+ Ajouter</button>
            </div>
            <div class="tuile-mode" id="t-arcenciel" onclick="setM('arcenciel')"><h3>Arc-en-ciel</h3><div class="tuile-icone">🌈</div></div>
            <div class="tuile-mode" id="t-respiration" onclick="setM('respiration')"><h3>Respiration</h3><div class="tuile-icone">🫁</div></div>
            <div class="tuile-mode" id="t-meteore" onclick="setM('meteore')"><h3>Météore</h3><div class="tuile-icone">🌠</div></div>
            <div class="tuile-mode" id="t-stroboscope" onclick="setM('stroboscope')"><h3>Strobo</h3><div class="tuile-icone">🚨</div></div>
            <div class="tuile-mode" id="t-rave" onclick="setM('rave')"><h3>Rave</h3><div class="tuile-icone">⚡</div></div>
        </div>
    </div>
    <script>
        let state = {mode:'eteint', vitesse:50, color:[0,255,0], gradient:[[0,0,255],[255,0,0]], multicolore:false, brightness:100, num_leds:20};
        function setM(m){ state.mode = m; envoyer(); }
        function addC(){ state.gradient.push([255,255,255]); buildPal(); setM('degrade'); }
        function remC(i){ if(state.gradient.length > 2){ state.gradient.splice(i,1); buildPal(); setM('degrade'); } }
        function upC(i, hex){
            state.gradient[i] = [parseInt(hex.slice(1,3),16), parseInt(hex.slice(3,5),16), parseInt(hex.slice(5,7),16)];
            setM('degrade');
        }
        function buildPal(){
            const z = document.getElementById('zone-degrade');
            z.innerHTML = "";
            state.gradient.forEach((c, i) => {
                const hex = "#" + c.map(x=>x.toString(16).padStart(2,'0')).join('');
                z.innerHTML += `<div class="palette-item" onclick="event.stopPropagation();">
                    <input type="color" value="${hex}" class="mini-palette" onchange="upC(${i}, this.value)">
                    <button class="btn-moins" onclick="remC(${i}); event.stopPropagation();">-</button>
                </div>`;
            });
        }
        function envoyer(){
            state.vitesse = parseInt(document.getElementById('vitesse-slider').value);
            state.brightness = parseInt(document.getElementById('bri-slider').value);
            state.multicolore = document.getElementById('cb-mc').checked;
            let c = document.getElementById('c-unique').value;
            state.color = [parseInt(c.slice(1,3),16), parseInt(c.slice(3,5),16), parseInt(c.slice(5,7),16)];
            document.getElementById('aff-v').innerText = state.vitesse + "%";
            document.getElementById('aff-b').innerText = state.brightness + "%";
            fetch('/api/etat', {method:'POST', body:JSON.stringify({
                mode: state.mode,
                vitesse: state.vitesse,
                brightness: state.brightness,
                multicolore: state.multicolore,
                couleurUnique: state.color,
                listeCouleursDegrade: state.gradient
            })});
            updUI();
        }
        function updUI(){
            document.querySelectorAll('.tuile-mode').forEach(t => t.classList.remove('actif'));
            const t = document.getElementById('t-' + state.mode);
            if(t) t.classList.add('actif');
        }
        fetch('/api/etat').then(r=>r.json()).then(d=>{
            state.mode = d.mode; state.vitesse = d.vitesse; state.brightness = d.brightness;
            state.color = d.color; state.gradient = d.gradient; state.multicolore = d.multicolore;
            state.num_leds = d.num_leds;
            document.getElementById('vitesse-slider').value = d.vitesse;
            document.getElementById('bri-slider').value = d.brightness;
            document.getElementById('cb-mc').checked = d.multicolore;
            document.getElementById('c-unique').value = "#" + d.color.map(x=>x.toString(16).padStart(2,'0')).join('');
            buildPal();
            updUI();
        });
    </script>
</body>
</html>"""


async def web_server():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", 80))
    s.listen(1)
    s.setblocking(False)
    while True:
        try:
            conn, addr = s.accept()
            conn.settimeout(0.5)
            try:
                req = conn.recv(1024).decode()
                if "POST /api/etat" in req:
                    body = req.split("\r\n\r\n")[1]
                    data = json.loads(body)
                    if "mode" in data:
                        state["mode"] = data["mode"]
                    if "vitesse" in data:
                        state["vitesse"] = int(data["vitesse"])
                    if "brightness" in data:
                        state["brightness"] = int(data["brightness"])
                    if "multicolore" in data:
                        state["multicolore"] = data["multicolore"]
                    if "couleurUnique" in data:
                        state["color"] = data["couleurUnique"]
                    if "listeCouleursDegrade" in data:
                        state["gradient"] = data["listeCouleursDegrade"]
                    save_state()
                    conn.sendall('HTTP/1.1 200 OK\r\n\r\n{"ok":true}')
                elif "GET /api/etat" in req:
                    conn.sendall(
                        "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n"
                        + json.dumps(state)
                    )
                else:
                    conn.sendall(
                        "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\n" + HTML
                    )
            except:
                pass
            conn.close()
        except:
            await uasyncio.sleep_ms(10)


async def anim_task():
    cnt = 0.0
    while True:
        update_leds(cnt, time.ticks_ms())
        v = state["vitesse"]
        cnt = (cnt + 0.2 + v / 100.0 * 8) % 256
        await uasyncio.sleep_ms(20)


async def main():
    global buffer_leds
    load_state()
    
    # Élimination des conflits de fichiers mémoires
    state["num_leds"] = NUM_LEDS
    buffer_leds = bytearray(state["num_leds"] * 3)
    
    w = network.WLAN(network.STA_IF)
    w.active(True)
    w.connect(WIFI_SSID, WIFI_PASSWORD)
    while not w.isconnected():
        await uasyncio.sleep(1)
    print("IP:", w.ifconfig()[0])
    uasyncio.create_task(web_server())
    uasyncio.create_task(anim_task())
    while True:
        await uasyncio.sleep(1)


if __name__ == "__main__":
    try:
        uasyncio.run(main())
    except:
        pass
