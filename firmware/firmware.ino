/**
 * Smart Security Box - ESP32 Firmware
 * 
 * Hardware Requirements:
 * - ESP32 Development Board
 * - 4x4 Matrix Keypad
 * - Solenoid Lock (connected via Relay/MOSFET)
 * - I2C 16x2 LCD Screen (Address usually 0x27 or 0x3F)
 * - LED (Status indicators)
 * - Buzzer (Feedback)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <Keypad.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

// --- Configuration ---
const char* ssid = "DESKTOP-R4OJRFF 5775";
const char* password = "#4R3544c";
const char* serverUrl = "http://192.168.1.139:5000/verify-pin";
const char* heartbeatUrl = "http://192.168.1.139:5000/heartbeat";
const char* deviceId = "DEVICE_001";
const char* apiKey = "secure-api-key-999";

// Offline Fallback Master PIN
const char* masterPin = "224434"; 

// Pin Definitions
const int LOCK_PIN = 23;    // GPIO for Solenoid Lock (Power via Relay/MOSFET)
const int BUZZER_PIN = 25;  // GPIO for Buzzer
const int GREEN_LED = 26;   // GPIO for Success LED
const int RED_LED = 33;     // GPIO for Error LED

// Keypad Configuration
const byte ROWS = 4;
const byte COLS = 4;
char keys[ROWS][COLS] = {
  {'1','2','3','A'},
  {'4','5','6','B'},
  {'7','8','9','C'},
  {'*','0','#','D'}
};
byte rowPins[ROWS] = {15, 27, 4, 13}; // GPIO 2 -> 27 (user rewired)
byte colPins[COLS] = {14, 12, 18, 19}; // GPIO 5 -> 12 (user rewired)

Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

// LCD Setup (16 chars, 2 lines)
LiquidCrystal_I2C lcd(0x27, 16, 2); 

// Variables
String inputBuffer = "";
bool isLockedOut = false;
bool otpActive = false; // Flag to track if OTP is currently active
unsigned long lockoutEndTime = 0;
unsigned long lastHeartbeat = 0;
const unsigned long heartbeatInterval = 30000; // 30 seconds for faster response

// Helper: Update LCD Display
void updateDisplay(const char* line1, const char* line2 = "") {
  lcd.clear();
  lcd.setCursor(0, 0);
  lcd.print(line1);
  lcd.setCursor(0, 1);
  lcd.print(line2);
}

void setup() {
  Serial.begin(115200);
  
  // LCD Init
  Wire.begin(21, 22); // SDA=21, SCL=22
  lcd.init();
  lcd.backlight();
  updateDisplay("Security Box", "Init...");

  pinMode(LOCK_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(GREEN_LED, OUTPUT);
  pinMode(RED_LED, OUTPUT);
  
  digitalWrite(LOCK_PIN, LOW); // Lock engaged
  
  setupWiFi();
  updateDisplay("No available pin", "");
}

void loop() {
  static unsigned long lastLoopLog = 0;
  if (millis() - lastLoopLog > 5000) {
    Serial.println("DEBUG: Loop running...");
    lastLoopLog = millis();
  }
  handleKeypad();
  handleHeartbeat();
  handleLockout();
}

void setupWiFi() {
  updateDisplay("Connecting WiFi", "...");
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nConnected to WiFi");

  updateDisplay("Connecting to...", "server...");
  
  HTTPClient http;
  http.begin(heartbeatUrl);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-KEY", apiKey);

  StaticJsonDocument<64> doc;
  doc["device_id"] = deviceId;
  String requestBody;
  serializeJson(doc, requestBody);
  http.setTimeout(5000);
  
  int httpCode = http.POST(requestBody);
  http.end();

  if (httpCode == HTTP_CODE_OK) {
    updateDisplay("Connected", "");
    for(int i=0; i<3; i++) {
      digitalWrite(GREEN_LED, HIGH);
      delay(200);
      digitalWrite(GREEN_LED, LOW);
      delay(200);
    }
    delay(1000);
  } else {
    updateDisplay("Couldnt connect", "try again later");
    digitalWrite(RED_LED, HIGH);
    delay(3000);
    digitalWrite(RED_LED, LOW);
  }
}

void handleKeypad() {
  if (isLockedOut) return;

  char key = keypad.getKey();
  if (key) {
    Serial.print("DEBUG: Key Pressed ["); Serial.print(key); Serial.println("]");
    
    // Immediate Buzzer Feedback
    tone(BUZZER_PIN, 1000, 100);
    digitalWrite(BUZZER_PIN, HIGH);
    
    if (key == '#') {
      if (inputBuffer.length() > 0) {
        verifyPIN(inputBuffer);
      }
      inputBuffer = "";
    } else if (key == '*') {
      inputBuffer = "";
      if (otpActive) updateDisplay("Enter password", "");
      else updateDisplay("No available pin", "");
    } else {
      inputBuffer += key;
      if (!otpActive) {
         lcd.setCursor(0, 0); lcd.print("No available pin");
         lcd.setCursor(0, 1); lcd.print("P:"); lcd.print(inputBuffer);
         lcd.print("                ");
      } else {
         lcd.setCursor(0, 0); lcd.print("Enter password  ");
         lcd.setCursor(0, 1); lcd.print("P:"); lcd.print(inputBuffer);
         lcd.print("                ");
      }
    }
    delay(50); // Small debounce/stabalize
    digitalWrite(BUZZER_PIN, LOW);
  }
}

void verifyPIN(String pin) {
  updateDisplay("Verifying...", "Please wait");
  
  // 1. Check Offline Fallback First
  if (pin == masterPin) {
    handleSuccess("Master Access");
    return;
  }

  // 2. Check Cloud API
  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(serverUrl);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-API-KEY", apiKey);

    StaticJsonDocument<128> doc;
    doc["device_id"] = deviceId;
    doc["pin"] = pin;

    String requestBody;
    serializeJson(doc, requestBody);

    int httpResponseCode = http.POST(requestBody);

    if (httpResponseCode > 0) {
      String response = http.getString();
      StaticJsonDocument<256> resDoc;
      deserializeJson(resDoc, response);
      
      bool unlock = resDoc["unlock"] | false;
      const char* status = resDoc["status"] | "failure";
      
      if (unlock) {
        handleSuccess("Access Granted");
      } else if (String(status) == "locked") {
        int duration = resDoc["lockout_time"] | 300;
        handleLockout(duration);
      } else {
        handleFailure("Invalid PIN");
      }
    } else {
      updateDisplay("Server Error", "Check Conn");
      delay(2000);
      updateDisplay(otpActive ? "Enter password" : "No available pin", "");
    }
    http.end();
  } else {
    handleFailure("Offline Mode");
  }
}

void handleSuccess(const char* msg) {
  updateDisplay("Access granted", "");
  digitalWrite(LOCK_PIN, HIGH);
  digitalWrite(GREEN_LED, HIGH);
  tone(BUZZER_PIN, 1500, 500);
  delay(5000); 
  digitalWrite(LOCK_PIN, LOW);
  digitalWrite(GREEN_LED, LOW);
  updateDisplay(otpActive ? "Enter password" : "No available pin", "");
}

void handleFailure(const char* msg) {
  updateDisplay("Incorrect pin,", "try again");
  digitalWrite(RED_LED, HIGH);
  tone(BUZZER_PIN, 500, 1000);
  delay(2000);
  digitalWrite(RED_LED, LOW);
  updateDisplay(otpActive ? "Enter password" : "No available pin", "");
}

void handleLockout(int seconds) {
  isLockedOut = true;
  updateDisplay("Too many wrong", "system logout");
  tone(BUZZER_PIN, 200, 1000);
}

void handleLockout() {
  // Lockout logic is now controlled by the backend heartbeat
  // Do nothing here
}

void handleHeartbeat() {
  if (millis() - lastHeartbeat > heartbeatInterval) {
    lastHeartbeat = millis();
    if (WiFi.status() == WL_CONNECTED) {
      HTTPClient http;
      http.begin(heartbeatUrl);
      http.addHeader("Content-Type", "application/json");
      http.addHeader("X-API-KEY", apiKey);

      StaticJsonDocument<64> doc;
      doc["device_id"] = deviceId;

      String requestBody;
      serializeJson(doc, requestBody);
      http.setTimeout(5000); 
      int httpCode = http.POST(requestBody);

      if (httpCode == HTTP_CODE_OK) {
        String payload = http.getString();
        StaticJsonDocument<128> resDoc;
        deserializeJson(resDoc, payload);
        bool serverHasOtp = resDoc["has_otp"] | false;
        bool isLocked = resDoc["is_locked"] | false;
        Serial.print("DEBUG: Heartbeat Success. OTP Pending: "); Serial.println(serverHasOtp);
        
        if (isLocked) {
          if (!isLockedOut) {
            isLockedOut = true;
            updateDisplay("Too many wrong", "system logout");
          }
        } else {
          if (isLockedOut) {
            isLockedOut = false; // Reset by admin
            inputBuffer = "";
            updateDisplay(serverHasOtp ? "Enter password" : "No available pin", "");
          }
          if (serverHasOtp && !otpActive) {
            otpActive = true;
            inputBuffer = "";
            updateDisplay("Enter password", "");
          } else if (!serverHasOtp && otpActive) {
            otpActive = false;
            inputBuffer = "";
            updateDisplay("No available pin", "");
          }
        }
      } else {
        Serial.print("DEBUG: Heartbeat Failed. HTTP Code: "); Serial.println(httpCode);
        if (httpCode == -1) Serial.println("DEBUG: Connection Refused/Timeout");
      }
      http.end();
    } else {
      Serial.println("DEBUG: Heartbeat skipped. WiFi Disconnected.");
    }
  }
}
