const int leds[] = {2, 3, 4, 5, 6, 7, 10};

void setup() {
  for (int i = 0; i < 7; i++) {
    pinMode(leds[i], OUTPUT);
    digitalWrite(leds[i], LOW);
  }

  pinMode(8, OUTPUT);
  pinMode(9, OUTPUT);
  digitalWrite(8, LOW);
  digitalWrite(9, LOW);
}

void loop() {
  for (int i = 0; i < 7; i++) {
    digitalWrite(leds[i], HIGH);
    delay(1500);
    digitalWrite(leds[i], LOW);
    delay(300);
  }

  delay(2000);
}