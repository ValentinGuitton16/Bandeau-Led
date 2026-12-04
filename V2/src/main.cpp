#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <FastLED.h>
#include <Preferences.h>

// --- Configuration du Bandeau LED ---
#define LED_PIN     13       // Broche de données
#define NUM_LEDS    100        // Nombre de LEDs
#define LED_TYPE    WS2812B 
#define COLOR_ORDER RBG      // L'ordre des couleurs déduit

CRGB leds[NUM_LEDS];
WebServer server(80);
Preferences preferences;

// --- Configuration WiFi ---
const char* ssid = "Freebox-082753";
const char* password = "wc546q37zxqkfkknqdv9tw";

// --- Variables d'état ---
int currentMode = 1; // 0=Fixe, 1=Défilant gauche-droite, 2=Cycle multicolore
uint8_t staticRed = 255;
uint8_t staticGreen = 255;
uint8_t staticBlue = 255;
uint8_t currentBrightness = 255; // Luminosité (0-255)

uint8_t hue = 0;
unsigned long lastUpdate = 0;

// --- Interface Web HTML/CSS/JS ---
const char index_html[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Contrôle Bandeau LED</title>
    <style>
        body { font-family: sans-serif; text-align: center; background-color: #222; color: white; padding: 20px; }
        .btn { padding: 15px 30px; font-size: 18px; margin: 10px; cursor: pointer; border: none; border-radius: 8px; background-color: #4CAF50; color: white; width: 80%; max-width: 300px; }
        .btn:active { background-color: #5c5db4; }
        input[type=color] { width: 100px; height: 50px; border: none; cursor: pointer; background: none; }
        .slider { width: 80%; max-width: 300px; margin: 20px 0; }
        .container { max-width: 400px; margin: auto; background: #333; padding: 20px; border-radius: 12px; box-shadow: 0 4px 8px rgba(0,0,0,0.5); }
    </style>
</head>
<body>
    <div class="container">
        <h2>Contrôle LED ESP32</h2>
        
        <h3>Luminosité</h3>
        <input type="range" min="0" max="255" value="%BRIGHTNESS%" class="slider" id="brightnessSlider" onchange="setBrightness(this.value)">
        
        <hr style="border-color: #555; margin: 20px 0;">

        <button class="btn" onclick="setMode(1)">🌈 Arc-en-ciel Défilant</button><br>
        <button class="btn" onclick="setMode(2)">🎨 Cycle Multicolore</button><br>
        
        <hr style="border-color: #555; margin: 20px 0;">
        
        <h3>Couleur Fixe</h3>
        <input type="color" id="colorPicker" value="%COLORHEX%" onchange="setColor(this.value)"><br>
        <button class="btn" onclick="setMode(0)">Appliquer Couleur</button>
    </div>
    <script>
        // Met à jour la luminosité au mouvement (sans spammer le serveur)
        let debounceTimer;
        document.getElementById('brightnessSlider').addEventListener('input', function() {
            clearTimeout(debounceTimer);
            let val = this.value;
            debounceTimer = setTimeout(() => { fetch('/set?brightness=' + val); }, 100);
        });

        function setMode(mode) {
            fetch('/set?mode=' + mode);
        }
        function setColor(hex) {
            let r = parseInt(hex.substr(1,2), 16);
            let g = parseInt(hex.substr(3,2), 16);
            let b = parseInt(hex.substr(5,2), 16);
            fetch(`/set?mode=0&r=${r}&g=${g}&b=${b}`);
        }
        function setBrightness(val) {
            fetch('/set?brightness=' + val);
        }
    </script>
</body>
</html>
)rawliteral";

void handleRoot() {
  String html = index_html;
  
  // Injecter la valeur actuelle de luminosité
  html.replace("%BRIGHTNESS%", String(currentBrightness));
  
  // Injecter la valeur hexadécimale de la couleur
  char hexColor[8];
  sprintf(hexColor, "#%02x%02x%02x", staticRed, staticGreen, staticBlue);
  html.replace("%COLORHEX%", String(hexColor));
  
  server.send(200, "text/html", html);
}

void handleSet() {
  if (server.hasArg("mode")) {
    currentMode = server.arg("mode").toInt();
    preferences.putInt("mode", currentMode);
  }
  if (server.hasArg("r") && server.hasArg("g") && server.hasArg("b")) {
    staticRed = server.arg("r").toInt();
    staticGreen = server.arg("b").toInt();
    staticBlue = server.arg("g").toInt();
    preferences.putUChar("r", staticRed);
    preferences.putUChar("g", staticGreen);
    preferences.putUChar("b", staticBlue);
  }
  if (server.hasArg("brightness")) {
    currentBrightness = server.arg("brightness").toInt();
    FastLED.setBrightness(currentBrightness);
    preferences.putUChar("brightness", currentBrightness);
  }
  server.send(200, "text/plain", "OK");
}

void setup() {
  Serial.begin(115200);

  // Charger les paramètres sauvegardés
  preferences.begin("led-app", false);
  currentMode = preferences.getInt("mode", 1);
  staticRed = preferences.getUChar("r", 255);
  staticGreen = preferences.getUChar("g", 255);
  staticBlue = preferences.getUChar("b", 255);
  currentBrightness = preferences.getUChar("brightness", 255);

  // Initialisation FastLED
  FastLED.addLeds<LED_TYPE, LED_PIN, COLOR_ORDER>(leds, NUM_LEDS).setCorrection(TypicalLEDStrip);
  FastLED.setBrightness(currentBrightness);

  // Connexion WiFi
  WiFi.begin(ssid, password);
  Serial.print("Connexion au WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnecté!");
  Serial.print("Adresse IP: ");
  Serial.println(WiFi.localIP());

  // Serveur Web
  server.on("/", handleRoot);
  server.on("/set", handleSet);
  server.begin();
}

void loop() {
  server.handleClient();

  // Animation (non bloquante)
  unsigned long currentMillis = millis();

  if (currentMode == 0) {
    fill_solid(leds, NUM_LEDS, CRGB(staticRed, staticGreen, staticBlue));
    FastLED.show();
  }
  else if (currentMode == 1) {
    if (currentMillis - lastUpdate > 20) {
      lastUpdate = currentMillis;
      fill_rainbow(leds, NUM_LEDS, hue, 7);
      hue--;
      FastLED.show();
    }
  }
  else if (currentMode == 2) {
    if (currentMillis - lastUpdate > 50) {
      lastUpdate = currentMillis;
      fill_solid(leds, NUM_LEDS, CHSV(hue, 255, 255));
      hue++;
      FastLED.show();
    }
  }
}
