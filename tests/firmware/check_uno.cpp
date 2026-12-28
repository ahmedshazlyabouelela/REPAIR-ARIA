#include "../../firmware/REPAIR_UNO/REPAIR_UNO.ino"
static void input(const char *s){Serial.input=s;loop();}
int main(){
  setup();assert(!pinState[8]&&!pinState[9]);
  input("REPAIR-U/1,A,1,1,");assert(!pinState[8]);
  input("17\r\n");assert(pinState[8]&&pinState[9]);
  assert(Serial.output.find("REPAIR-U/1,ACK,1,17\n")!=std::string::npos);
  fakeTime=115;loop();assert(!pinState[9]&&pinState[8]);
  fakeTime=255;loop();assert(pinState[9]);fakeTime=505;loop();assert(pinState[9]);
  fakeTime=780;input("REPAIR-U/1,A,1,1,17\n");assert(!pinState[9]&&pinState[8]);
  input("REPAIR-U/1,A,1,0,1\n");assert(!pinState[9]&&pinState[8]); // replay is silent
  input("REPAIR-U/1,A,0,0,0\n");assert(!pinState[8]&&!pinState[9]);
  input("REPAIR/1,STATE,1,1,1,1\nREPAIR-U/1,A,1,1,0\n");assert(!pinState[8]);
  fakeTime=900;input("REPAIR-U/1,A,1,1,19\n");assert(pinState[8]&&pinState[9]);
  fakeTime=4100;loop();assert(!pinState[8]&&!pinState[9]); // link watchdog
}
