"""Local safety policy owned by the power operator; affects only the model."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ThermalPort:
    tick: Callable
    active: Callable
    isolate: Callable
    record: Callable


class ThermalSafetyPolicy:
    """A latching rule on the simulation world; cooling permits manual reset."""

    def __init__(self, port, threshold):
        self.port = port
        self.threshold = threshold
        self.latest_temperature = None
        self.source = None
        self.trigger_source = None
        self.belief='unknown'
        self.observed_tick=None
        self.last_decision=None

    def describe(self,kind,reason,action,source,temp):
        self.last_decision=dict(tick=self.port.tick(),source=source,temp_c=temp,belief=self.belief,
                                decision=reason,action=action)
        self.port.record(kind,'power_op',reason,**self.last_decision)

    def observe(self, temp_c, source):
        previous=(self.belief,self.source)
        self.latest_temperature = temp_c
        self.observed_tick=self.port.tick()
        self.source = source
        self.belief=('hot' if temp_c>=self.threshold else 'cooled' if temp_c<=self.threshold-3 else 'warm')
        if previous != (self.belief,source):
            self.describe('SENSOR_PERCEPT','Update thermal belief','observe',source,temp_c)
            if self.port.active() and self.belief=='cooled':
                self.describe('COOLING_CONFIRMED','Cooling observed; operator reset required','hold isolation',source,temp_c)
        if self.port.active() or temp_c < self.threshold:
            return False
        self.trigger_source = source
        self.describe('SAFETY_DECISION','Threshold reached; isolate simulated power','isolate',source,temp_c)
        self.port.isolate(True, temp_c=temp_c, threshold_c=self.threshold, source=source)
        return True

    def reset(self, *, sensor_fresh=False):
        if not self.port.active():
            raise ValueError('The thermal interlock is not active')
        if self.trigger_source == 'esp32' and (self.source != 'esp32' or not sensor_fresh):
            raise ValueError('A fresh ESP32 reading is needed for reset')
        if self.latest_temperature is None or self.latest_temperature > self.threshold - 3:
            raise ValueError(f'Cool to {self.threshold - 3:g} °C or below before resetting')
        self.describe('SAFETY_DECISION','Cooling and manual or scheduled reset accepted','reconnect',self.source,self.latest_temperature)
        self.port.isolate(False, temp_c=self.latest_temperature, source=self.source)
        self.trigger_source = None

    def state(self):
        reset_at = self.threshold - 3
        return {'belief':self.belief,'observed_tick':self.observed_tick,'agent':'power_op',
                'decision':self.last_decision,'active': self.port.active(), 'threshold_c': self.threshold,
                'reset_below_c': reset_at, 'latest_temperature': self.latest_temperature,
                'source': self.source, 'trigger_source': self.trigger_source,
                'cooled': self.latest_temperature is not None
                    and self.latest_temperature <= reset_at}


