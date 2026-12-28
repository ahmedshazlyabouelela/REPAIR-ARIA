"""Optional USB serial readout for a low-voltage REPAIR maquette."""
from __future__ import annotations

import threading
import time

from experiments import number

BAUD = 115200
FRESH_SECONDS = 5
PROTOCOL = 'REPAIR/1'
SERVICES = ('power', 'water', 'telecom')


def parse_line(raw):
    if len(raw) > 96:
        return None
    pieces = raw.decode('ascii', errors='replace').strip().split(',')
    if pieces == [PROTOCOL, 'READY']:
        return {'kind': 'ready'}
    if pieces == [PROTOCOL, 'SENSOR_ERROR']:
        return {'kind': 'sensor_error'}
    if len(pieces) == 4 and pieces[:2] == [PROTOCOL, 'T']:
        try:
            return {'kind': 'temperature',
                    'temp_c': number(float(pieces[2]), -40, 125, 'temperature'),
                    'humidity_pct': number(float(pieces[3]), 0, 100, 'humidity')}
        except ValueError:
            return None
    return None


def state_line(services, alarm=False):
    if services is None:
        return f'{PROTOCOL},UNKNOWN\n'.encode('ascii')
    values = ','.join('1' if services[key] else '0' for key in SERVICES)
    return f'{PROTOCOL},STATE,{values},{int(alarm)}\n'.encode('ascii')


class SerialBridge:
    device_name='ESP32'
    parse=staticmethod(parse_line)
    idle_output=state_line(None)

    def __init__(self, on_sample, *, serial_factory=None, clock=time.monotonic, on_health=None):
        self.on_sample = on_sample
        self.on_health=on_health
        self.ack=None
        self.serial_factory = serial_factory
        self.clock = clock
        self.lock = threading.RLock()
        self.lifecycle = threading.Lock()
        self.stop = threading.Event()
        self.worker = None
        self.port = None
        self.connected = False
        self.ready = False
        self.observed_at = None
        self.sample = None
        self.sensor_error = False
        self.error = None
        self.output = self.idle_output

    @staticmethod
    def ports():
        try:
            from serial.tools import list_ports
        except ImportError:
            return {'installed': False, 'ports': []}
        return {'installed': True, 'ports': [
            {'device': port.device, 'description': port.description}
            for port in sorted(list_ports.comports(), key=lambda item: item.device)
        ]}

    def connect(self, port):
        if not isinstance(port, str) or not port or len(port) > 120:
            raise ValueError(f'Choose the {self.device_name} serial port first')
        factory = self.serial_factory
        if factory is None:
            available = self.ports()
            if not available['installed']:
                raise ValueError('Install pyserial for USB connection')
            if port not in {entry['device'] for entry in available['ports']}:
                raise ValueError('Select an available USB serial port')
            from serial import Serial
            factory = Serial
        with self.lifecycle:
            self._disconnect()
            with self.lock:
                self.ack=None
                self.port = port
                self.ready = False
                self.observed_at = None
                self.sample = None
                self.error = None
                self.sensor_error = False
                self.stop = threading.Event()
                self.worker = threading.Thread(target=self._run, args=(factory, port, self.stop),
                                               daemon=True, name='repair-'+self.device_name+'-usb')
                self.worker.start()

    def disconnect(self):
        with self.lifecycle:
            self._disconnect()

    def _disconnect(self):
        with self.lock:
            worker = self.worker
            self.stop.set()
        if worker is not None:
            worker.join(timeout=1.5)
            if worker.is_alive():
                raise ValueError('The serial port is still closing')
        with self.lock:
            self.worker = None
            self.connected = False
            self.ready = False
            self.ack=None
            self.port = None
            self.observed_at = None
            self.sample = None
            self.sensor_error = False
            self.error = None

    def set_output(self, services, alarm=False):
        with self.lock:
            self.output = state_line(services, alarm)

    def state(self):
        with self.lock:
            age = None if self.observed_at is None else max(0, self.clock() - self.observed_at)
            fresh = bool(self.connected and not self.sensor_error and age is not None
                         and age <= FRESH_SECONDS)
            return {'port': self.port, 'connected': self.connected, 'ready': self.ready,
                    'fresh': fresh, 'age_s': None if age is None else round(age, 1),
                    'sample': self.sample, 'sensor_error': self.sensor_error, 'error': self.error,'ack':self.ack}

    def extra_output(self):
        return None

    def _run(self, factory, port, stop):
        try:
            with factory(port, BAUD, timeout=0.2, write_timeout=0.5) as serial:
                with self.lock:
                    self.connected = True
                last_write = -1.0
                last_output = None
                last_extra = None
                last_extra_write = -1.0
                buffer = bytearray()
                discard = False
                health_seen=None
                while not stop.is_set():
                    now = self.clock()
                    with self.lock:
                        output = self.output
                    extra = self.extra_output()
                    if extra is not None and (extra != last_extra or now - last_extra_write >= 1.0):
                        serial.write(extra)
                        last_extra, last_extra_write = extra, now
                    if output != last_output or now - last_write >= 1.0:
                        serial.write(output)
                        last_output, last_write = output, now
                    # A serial timeout can split a line. Retain a bounded prefix
                    # until newline and discard the remainder of oversized lines.
                    for byte in serial.read_until(size=128):
                        if byte != 10:
                            if not discard:
                                buffer.append(byte)
                                if len(buffer) > 96:
                                    buffer.clear()
                                    discard = True
                            continue
                        item = None if discard else self.parse(bytes(buffer))
                        buffer.clear()
                        discard = False
                        if item is None:
                            continue
                        with self.lock:
                            self.ready = True
                            if item['kind']=='ack': self.ack=item
                            if item['kind'] == 'sensor_error':
                                self.sensor_error = True
                            elif item['kind'] == 'temperature':
                                self.sensor_error = False
                                self.observed_at = self.clock()
                                self.sample = {key: item[key] for key in ('temp_c', 'humidity_pct')}
                        if item['kind'] == 'temperature' and not stop.is_set():
                            self.on_sample(item['temp_c'], item['humidity_pct'])
                    if self.on_health and not stop.is_set():
                        state=self.state()
                        status=('sensor_error' if state['sensor_error'] else 'fresh' if state['fresh']
                                else 'stale' if state['sample'] else 'waiting')
                        if status!=health_seen:
                            health_seen=status
                            self.on_health(status)
                if self.device_name == "Uno":
                    serial.write(b"REPAIR-U/1,D,0,0,0\n")
                serial.write(self.idle_output)
        except Exception as error:
            with self.lock:
                if not stop.is_set():
                    self.error = str(error)
        finally:
            with self.lock:
                self.connected = False
                self.ready = False
            if self.on_health and not stop.is_set(): self.on_health('disconnected')


class UnoBridge(SerialBridge):
    device_name='Uno'
    idle_output=b'REPAIR-U/1,A,0,0,0\n'

    def __init__(self, **kwargs):
        super().__init__(None,**kwargs)
        self.dispatch = (0, 0, 0)
        self.dispatch_at = None
        self.negotiation_until = 0

    def set_dispatch(self, phase, modabbir, agenticcore):
        if type(phase) is not int or phase not in range(4) or any(type(v) is not bool for v in (modabbir, agenticcore)):
            raise ValueError('Invalid dispatch indicator state')
        if (phase == 2) != (modabbir or agenticcore):
            raise ValueError('Invalid selected suppliers')
        with self.lock:
            now = self.clock()
            if phase == 1 and self.dispatch[0] != 1:
                self.negotiation_until = now + 1.2
            elif phase == 0:
                self.negotiation_until = 0
            self.dispatch = (phase, int(modabbir), int(agenticcore))
            self.dispatch_at = now

    def extra_output(self):
        with self.lock:
            now = self.clock()
            if self.dispatch_at is None:
                return None
            phase, m, a = self.dispatch
            if now - self.dispatch_at > 5:
                phase, m, a = 0, 0, 0
            elif phase in (2, 3) and now < self.negotiation_until:
                phase, m, a = 1, 0, 0
            return f'REPAIR-U/1,D,{phase},{m},{a}\n'.encode('ascii')

    @staticmethod
    def parse(raw):
        fields=raw.strip().split(b',')
        if fields==[b'REPAIR-U/1',b'READY']: return {'kind':'ready'}
        if (len(fields)==4 and fields[:2]==[b'REPAIR-U/1',b'ACK'] and fields[2] in (b'0',b'1')
                and fields[3].isdigit() and len(fields[3])<=10):
            return {'kind':'ack','active':fields[2]==b'1','token':int(fields[3])}
        return None

    def set_alert(self, active, token=0, audible=True):
        with self.lock:
            self.output=(f'REPAIR-U/1,A,1,{int(audible)},{token}\n'.encode('ascii')
                         if active else self.idle_output)
