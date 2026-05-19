import urandom
import math
import time
import config
import wifi

current_automation_id = None
meteore_pos = 0.0

def genererCouleurArcEnCiel(position):
    position = 255 - position
    if position < 85:
        return [255 - position * 3, 0, int(position * 3)]
    if position < 170:
        position -= 85
        return [0, int(position * 3), 255 - int(position * 3)]
    position -= 170
    return [int(position * 3), 255 - int(position * 3), 0]

def couleur_flashy():
    val = urandom.getrandbits(8)
    cas = urandom.getrandbits(8) % 6
    if cas == 0: return (255, val, 0)
    elif cas == 1: return (255, 0, val)
    elif cas == 2: return (0, 255, val)
    elif cas == 3: return (0, val, 255)
    elif cas == 4: return (val, 255, 0)
    else: return (val, 0, 255)

def update_leds(compteurArcEnCiel, ticks_ms):
    global current_automation_id, meteore_pos
    
    lt = wifi.get_local_time()
    current_minutes = lt[3] * 60 + lt[4]
    current_day = lt[6]
    
    automation_declenchee = None
    active_color = None
    
    # 1. Résolution des automatisations
    for p in config.state.get("programmations", []):
        if not p.get("active", True): continue
        
        start_str = p.get("heureDepart", "19:30")
        try:
            start_h, start_m = map(int, start_str.split(':'))
        except:
            start_h, start_m = 0, 0
        start_minutes = start_h * 60 + start_m
        
        target_str = p.get("heureArrivee", "20:00")
        try:
            target_h, target_m = map(int, target_str.split(':'))
        except:
            target_h, target_m = 0, 0
        target_minutes = target_h * 60 + target_m
        
        cd = p.get("couleurDepart", [0, 0, 0])
        ca = p.get("couleurArrivee", [255, 153, 0])
        jours_actifs = p.get("joursActifs", [True]*7)
        
        total_dur = (target_minutes - start_minutes + 1440) % 1440
        elapsed = (current_minutes - start_minutes + 1440) % 1440
        
        cycle_start_day = current_day
        if current_minutes < start_minutes and elapsed < total_dur + 720:
            cycle_start_day = (current_day - 1) % 7
            
        if jours_actifs[cycle_start_day]:
            if total_dur == 0:
                if elapsed >= 0 and elapsed < 720:
                    automation_declenchee = p
                    active_color = (ca[0], ca[1], ca[2])
                    break
            else:
                if elapsed <= total_dur:
                    ratio = elapsed / float(total_dur)
                    r = int(cd[0] + (ca[0] - cd[0]) * ratio)
                    g = int(cd[1] + (ca[1] - cd[1]) * ratio)
                    b = int(cd[2] + (ca[2] - cd[2]) * ratio)
                    active_color = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
                    automation_declenchee = p
                    break
                elif elapsed < total_dur + 720:
                    active_color = (ca[0], ca[1], ca[2])
                    automation_declenchee = p
                    break

    # 2. Override du mode auto
    if automation_declenchee:
        p_id = automation_declenchee.get("id", -1)
        if current_automation_id != p_id:
            config.state["mode"] = "auto"
            current_automation_id = p_id
    else:
        current_automation_id = None
        if config.state["mode"] == "auto":
            config.state["mode"] = "eteint"

    # 3. Application du mode courant
    vitesse = int(config.state.get("vitesse", 50))
    c_unique = config.state["color"]
    num_leds = config.state["num_leds"]
    np_obj = config.np

    if config.state["mode"] == "eteint":
        for i in range(num_leds):
            np_obj[i] = (0, 0, 0)
            
    elif config.state["mode"] == "couleur":
        for i in range(num_leds):
            np_obj[i] = (c_unique[0], c_unique[1], c_unique[2])
            
    elif config.state["mode"] == "degrade":
        couleurs = config.state["gradient"]
        nombreCouleurs = len(couleurs)
        segments = nombreCouleurs - 1
        if segments < 1: segments = 1
        ledsParSegment = (num_leds - 1) / segments if segments > 0 else 1
        
        for i in range(num_leds):
            indexSegment = int(i // ledsParSegment)
            if indexSegment >= segments: indexSegment = segments - 1
            
            positionDansSegment = i - (indexSegment * ledsParSegment)
            ratio = positionDansSegment / ledsParSegment if ledsParSegment > 0 else 0
            
            c1 = couleurs[indexSegment]
            c2 = couleurs[indexSegment + 1] if indexSegment + 1 < len(couleurs) else c1
            
            r = int(c1[0] + (c2[0] - c1[0]) * ratio)
            g = int(c1[1] + (c2[1] - c1[1]) * ratio)
            b = int(c1[2] + (c2[2] - c1[2]) * ratio)
            np_obj[i] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
            
    elif config.state["mode"] == "arcenciel":
        for i in range(num_leds):
            indice = int((i * 256 / num_leds) + compteurArcEnCiel) & 255
            np_obj[i] = genererCouleurArcEnCiel(indice)
            
    elif config.state["mode"] == "rave":
        prob = 0.8 - (vitesse / 200)
        if urandom.getrandbits(8) / 255.0 > prob:
            ledAleatoire = urandom.getrandbits(16) % num_leds
            np_obj[ledAleatoire] = (0, 0, 0)
            
        ledAleatoireFlash = urandom.getrandbits(16) % num_leds
        np_obj[ledAleatoireFlash] = couleur_flashy()

    elif config.state["mode"] == "respiration":
        freq = 0.0005 + (vitesse / 100000.0) * 3
        phase = ticks_ms * freq
        bri = (math.sin(phase) + 1) / 2
        if config.state.get("multicolore", False):
            cycle = int((phase + 1.570796) // 6.283185)
            indice = (cycle * 137) & 255
            base = genererCouleurArcEnCiel(indice)
        else:
            base = c_unique
        r = int(base[0] * bri)
        g = int(base[1] * bri)
        b = int(base[2] * bri)
        for i in range(num_leds):
            np_obj[i] = (r, g, b)

    elif config.state["mode"] == "meteore":
        pas = 0.1 + (vitesse / 100.0) * 1.5
        meteore_pos += pas
        if meteore_pos >= num_leds:
            meteore_pos = 0.0
        
        for i in range(num_leds):
            r, g, b = np_obj[i]
            np_obj[i] = (int(r * 0.7), int(g * 0.7), int(b * 0.7))
        
        head = int(meteore_pos)
        if head < num_leds:
            if config.state.get("multicolore", False):
                color = genererCouleurArcEnCiel(int(compteurArcEnCiel))
            else:
                color = (c_unique[0], c_unique[1], c_unique[2])
            np_obj[head] = color

    elif config.state["mode"] == "stroboscope":
        delai = max(20, 200 - int(vitesse * 1.8))
        if (ticks_ms // delai) % 2 == 0:
            if config.state.get("multicolore", False):
                cycle = ticks_ms // (delai * 2)
                indice = (cycle * 137) & 255
                color = genererCouleurArcEnCiel(indice)
            else:
                color = (c_unique[0], c_unique[1], c_unique[2])
            for i in range(num_leds):
                np_obj[i] = color
        else:
            for i in range(num_leds):
                np_obj[i] = (0, 0, 0)


    elif config.state["mode"] == "luminosite":
        val = 2048
        if config.adc is not None:
            try:
                val = config.adc.read()
            except:
                pass
        bri = 1.0 - (val / 4095.0)
        if bri < 0.05:
            bri = 0.0
        elif bri > 0.95:
            bri = 1.0
        for i in range(num_leds):
            if config.state.get("multicolore", False):
                indice = int(i * 256 / num_leds + compteurArcEnCiel) & 255
                base = genererCouleurArcEnCiel(indice)
            else:
                base = c_unique
            np_obj[i] = (int(base[0] * bri), int(base[1] * bri), int(base[2] * bri))

    elif config.state["mode"] == "auto":
        if active_color:
            for i in range(num_leds):
                np_obj[i] = active_color

    # Application de la luminosité globale (0-100)
    brightness = config.state.get("brightness", 100)
    if brightness < 100:
        factor = brightness / 100.0
        for i in range(num_leds):
            r, g, b = np_obj[i]
            np_obj[i] = (int(r * factor), int(g * factor), int(b * factor))

    np_obj.write()
