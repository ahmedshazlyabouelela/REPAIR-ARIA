#pragma once
#include <array>
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

constexpr int OUTPUT=1,HIGH=1,LOW=0;
inline unsigned long fakeTime=0;
inline std::array<bool,64> pinState{};
inline unsigned long millis(){return fakeTime;}
inline void delay(unsigned long t){fakeTime+=t;}
inline void pinMode(unsigned,int){}
inline void digitalWrite(unsigned n,int v){pinState.at(n)=v;}
inline void tone(unsigned n,unsigned){pinState.at(n)=true;}
inline void noTone(unsigned n){pinState.at(n)=false;}
struct SerialDouble {
  std::string input,output;
  void begin(unsigned long){}
  int available() const{return static_cast<int>(input.size());}
  int read(){int c=input.at(0);input.erase(0,1);return c;}
  void print(const char *s){output+=s;}
  void print(unsigned long n){output+=std::to_string(n);}
  void print(int n){output+=std::to_string(n);}
  void println(const char *s){print(s);output+="\n";}
  void println(unsigned long n){print(n);output+="\n";}
  void printf(const char *f,...){char buf[150];va_list ap;va_start(ap,f);::vsnprintf(buf,sizeof(buf),f,ap);va_end(ap);output+=buf;}
};
inline SerialDouble Serial;

