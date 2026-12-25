"""SensorHub: groups the doorway devices and turns them into zone samples
(D = IR-L or IR-R, U = US-1 or US-2) pushed onto the ordered queue."""
import queue
import threading
import time

import config as cfg
from devices.ir import IRDevice
from devices.pir import PIRDevice
from devices.ultrasonic import UltrasonicDevice


class SensorHub:
    def __init__(self, out_queue):
        self.queue = out_queue
        self.ir_left = IRDevice(cfg.IR_LEFT)
        self.ir_right = IRDevice(cfg.IR_RIGHT)
        self.us = [UltrasonicDevice("US1", cfg.US1_TRIG, cfg.US1_ECHO),
                   UltrasonicDevice("US2", cfg.US2_TRIG, cfg.US2_ECHO)]
        self.pir = PIRDevice(cfg.PIR_PIN)
        self.queue_overflowed = False
        self._stop = threading.Event()
        self._threads = []

    @property
    def d(self) -> bool:
        return self.ir_left.obstacle_detected or self.ir_right.obstacle_detected

    @property
    def u(self) -> bool:
        return any(s.obstructed for s in self.us)

    def faults(self) -> list:
        return [s.name for s in self.us if s.fault]

    def calibrate(self):
        for s in self.us:               # sequential, so the two never cross-talk
            s.calibrate()

    def start(self):
        for target in (self._scan_loop, self._sample_loop):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=1)

    def close(self):
        self.stop()
        for dev in (self.ir_left, self.ir_right, self.pir, *self.us):
            dev.close()

    def _scan_loop(self):
        while not self._stop.is_set():
            for s in self.us:           # alternate triggers with a guard time
                s.poll()
                self._stop.wait(cfg.US_GUARD_S)

    def _sample_loop(self):
        last = None
        while not self._stop.is_set():
            current = (self.d, self.u)
            if current != last:
                last = current
                try:
                    self.queue.put_nowait(("sample", time.monotonic(), *current))
                except queue.Full:
                    self.queue_overflowed = True
                    last = None         # retry next tick
            self._stop.wait(cfg.SAMPLER_PERIOD_S)
