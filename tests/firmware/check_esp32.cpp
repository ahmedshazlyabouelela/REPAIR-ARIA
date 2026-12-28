#include "../../firmware/REPAIR_ESP32/REPAIR_ESP32.ino"
static void input(const char *s){Serial.input=s;loop();}
int main(){
  Wire.sample={0x66,0x66,0x93,0x80,0x00,0xa2}; // SHT31 ~25°C / 50% RH
  setup();loop();
  assert(Serial.output.find("REPAIR/1,T,25.00,50.00")!=std::string::npos);
  input("REPAIR/1,STATE,0,1");input(",1,0\n");assert(!pinState[25]&&pinState[26]&&pinState[27]&&!pinState[33]);
  input("REPAIR/1,STATE,1,2,1,0\n");assert(!pinState[25]&&pinState[26]);
  input("REPAIR/1,STATE,0,0,0,1\n");assert(pinState[33]&&!pinState[25]);
  fakeTime+=1550;Wire.sample[2]^=1;loop();
  assert(Serial.output.find("REPAIR/1,SENSOR_ERROR")!=std::string::npos);
  fakeTime+=3500;loop();assert(!pinState[33]&&pinState[25]==pinState[26]&&pinState[26]==pinState[27]);
}
