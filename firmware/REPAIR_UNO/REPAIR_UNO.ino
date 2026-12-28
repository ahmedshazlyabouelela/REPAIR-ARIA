#include <Arduino.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>

// MODABBIR
const int M_Bid = 2;
const int M_Selected = 3;

// AgenticCore
const int A_Bid = 4;
const int A_Selected = 5;

// Factory Traffic Light
const int FactoryGreen = 6;
const int FactoryYellow = 7;
const int FactoryRed = 10;

// Warehouse
const int WarehouseLed = 8;
const int BuzzerPin = 9;

const unsigned long LinkTimeout = 3000;

char line[80];
uint8_t used = 0;
bool overflow = false;

unsigned long lastFrame = 0;
unsigned long burstAt = 0;
unsigned long lastSoundId = 0;

bool valid = false;
bool lit = false;
bool bursting = false;
bool soundOn = false;

// Arena states
// 0 = Idle
// 1 = Negotiation
// 2 = Success
// 3 = Failure

int arenaState = 0;
bool modabbirSelected = false;
bool agenticSelected = false;

unsigned long lastArenaFrame = 0;

void driveBuzzer(bool on) {
  if (on == soundOn) return;
  soundOn = on;
  digitalWrite(BuzzerPin, on ? HIGH : LOW);
}

void acceptLine() {

  // Robot Dispatch Arena
  const char arenaPrefix[] = "REPAIR-U/1,D,";

  if (strncmp(line, arenaPrefix,
              sizeof(arenaPrefix) - 1) == 0) {

    char* s = line + sizeof(arenaPrefix) - 1;

    if (strlen(s) != 5) return;
    if (s[0] < '0' || s[0] > '3') return;
    if (s[1] != ',' || s[3] != ',') return;
    if (s[2] != '0' && s[2] != '1') return;
    if (s[4] != '0' && s[4] != '1') return;

    arenaState = s[0] - '0';
    modabbirSelected = s[2] == '1';
    agenticSelected = s[4] == '1';

    lastArenaFrame = millis();

    Serial.println("REPAIR-U/1,DACK");
    return;
  }

  // Original warehouse alarm
  const char prefix[] = "REPAIR-U/1,A,";

  if (strncmp(line, prefix,
              sizeof(prefix) - 1)) return;

  char* s = line + sizeof(prefix) - 1;

  if (strlen(s) < 5 ||
      (s[0] != '0' && s[0] != '1') ||
      s[1] != ',' ||
      (s[2] != '0' && s[2] != '1') ||
      s[3] != ',') return;

  for (char* p = s + 4; *p; ++p) {
    if (*p < '0' || *p > '9') return;
  }

  errno = 0;
  char* end;

  unsigned long token =
      strtoul(s + 4, &end, 10);

  if (*end || errno == ERANGE ||
      (s[0] == '1' && token == 0) ||
      (s[0] == '0' &&
       (token != 0 || s[2] != '0'))) return;

  lit = s[0] == '1';
  lastFrame = millis();
  valid = true;

  if (!lit || s[2] == '0') {
    bursting = false;
    driveBuzzer(false);
  }
  else if (token != lastSoundId) {
    lastSoundId = token;
    burstAt = lastFrame;
    bursting = true;
  }

  Serial.print("REPAIR-U/1,ACK,");
  Serial.print(lit ? 1 : 0);
  Serial.print(",");
  Serial.println(token);
}

void setup() {

  int pins[] = {2,3,4,5,6,7,8,9,10};

  for (int i = 0; i < 9; i++) {
    pinMode(pins[i], OUTPUT);
    digitalWrite(pins[i], LOW);
  }

  Serial.begin(115200);
  Serial.println("REPAIR-U/1,READY");
}

void loop() {

  // Receive platform commands
  while (Serial.available()) {

    char c = char(Serial.read());

    if (c == '\r') continue;

    if (c == '\n') {

      if (!overflow) {
        line[used] = '\0';
        acceptLine();
      }

      used = 0;
      overflow = false;
    }
    else if (!overflow) {

      if (used < sizeof(line) - 1) {
        line[used++] = c;
      }
      else {
        overflow = true;
      }
    }
  }

  unsigned long now = millis();

  // Warehouse connection timeout
  if (valid && now - lastFrame >= LinkTimeout) {
    valid = false;
    lit = false;
    bursting = false;
  }

  digitalWrite(WarehouseLed,
               valid && lit ? HIGH : LOW);

  unsigned long elapsed = now - burstAt;

  if (bursting && elapsed >= 750) {
    bursting = false;
  }

  driveBuzzer(
    valid && bursting && elapsed % 250 < 110
  );

  // Arena connection timeout
  if (now - lastArenaFrame >= LinkTimeout) {
    arenaState = 0;
    modabbirSelected = false;
    agenticSelected = false;
  }

  bool blink = (now / 350) % 2;

  // Companies negotiation
  digitalWrite(M_Bid,
               arenaState == 1 && blink);

  digitalWrite(A_Bid,
               arenaState == 1 && blink);

  // Selected companies
  digitalWrite(M_Selected,
               arenaState == 2 &&
               modabbirSelected);

  digitalWrite(A_Selected,
               arenaState == 2 &&
               agenticSelected);

  // Factory status
  digitalWrite(FactoryGreen,
               arenaState == 2);

  digitalWrite(FactoryYellow,
               arenaState == 1);

  digitalWrite(FactoryRed,
               arenaState == 3);
}