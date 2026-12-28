#pragma once
#include <Arduino.h>
struct I2cDouble {
    std::vector<uint8_t> sample;
    unsigned status=0; unsigned cursor=0;
    void begin(int,int,int){}
    void beginTransmission(int){}
    void write(uint8_t){}
    unsigned endTransmission(){return status;}
    uint8_t requestFrom(uint8_t,uint8_t n){cursor=0;return sample.size()==n?n:0;}
    uint8_t read(){return sample.at(cursor++);}
};
inline I2cDouble Wire;
