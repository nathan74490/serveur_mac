from machine import Pin, I2C
from sensor import Sensor, SensorState
import time
import json


MPU_ADDR = 0x68
PWR_MGMT_1 = 0x6B
ACCEL_XOUT_H = 0x3B


class MPU6050Wirings:
    def __init__(self, i2c_id=0, scl=22, sda=21, freq=100000, addr=MPU_ADDR):
        self.i2c_id = i2c_id
        self.scl = scl
        self.sda = sda
        self.freq = freq
        self.addr = addr

    @staticmethod
    def default():
        return MPU6050Wirings(i2c_id=0, scl=22, sda=21, freq=100000, addr=MPU_ADDR)


class MPU6050State(SensorState):
    def __init__(self, ax=0, ay=0, az=0, gx=0, gy=0, gz=0, temp_c=0.0):
        self.ax = ax
        self.ay = ay
        self.az = az
        self.gx = gx
        self.gy = gy
        self.gz = gz
        self.temp_c = temp_c

    @property
    def ax_g(self):
        return self.ax / 16384.0

    @property
    def ay_g(self):
        return self.ay / 16384.0

    @property
    def az_g(self):
        return self.az / 16384.0

    @property
    def gx_dps(self):
        return self.gx / 131.0

    @property
    def gy_dps(self):
        return self.gy / 131.0

    @property
    def gz_dps(self):
        return self.gz / 131.0

    def __str__(self):
        return (
            "ACC(g): {:.3f} {:.3f} {:.3f} | GYRO(dps): {:.1f} {:.1f} {:.1f} | TEMP: {:.2f} C"
        ).format(
            self.ax_g,
            self.ay_g,
            self.az_g,
            self.gx_dps,
            self.gy_dps,
            self.gz_dps,
            self.temp_c,
        )

    def to_json(self):
        return json.dumps(
            {
                "x": int(self.ax),
                "y": int(self.ay),
                "z": int(self.az),
            }
        )


class MPU6050(Sensor):
    def __init__(self, wiring, on_changed_fn=None, read_interval_ms=200):
        self.wiring = wiring
        self.on_changed_fn = on_changed_fn
        self.read_interval_ms = read_interval_ms
        self._last_read_ms = 0

        self.i2c = I2C(
            wiring.i2c_id,
            scl=Pin(wiring.scl),
            sda=Pin(wiring.sda),
            freq=wiring.freq,
        )

        self.state = MPU6050State()
        self._wake()

    def _wake(self):
        try:
            self._write_reg(PWR_MGMT_1, 0)
            time.sleep_ms(100)
        except Exception:
            pass

    def _write_reg(self, reg, val):
        self.i2c.writeto_mem(self.wiring.addr, reg, bytes([val & 0xFF]))

    def _read_bytes(self, reg, n):
        return self.i2c.readfrom_mem(self.wiring.addr, reg, n)

    @staticmethod
    def _to_int16(h, l):
        v = (h << 8) | l
        return v - 65536 if v & 0x8000 else v

    def read(self):
        now = time.ticks_ms()
        if self.read_interval_ms:
            if time.ticks_diff(now, self._last_read_ms) < self.read_interval_ms:
                return self.state
        self._last_read_ms = now

        try:
            d = self._read_bytes(ACCEL_XOUT_H, 14)

            ax = self._to_int16(d[0], d[1])
            ay = self._to_int16(d[2], d[3])
            az = self._to_int16(d[4], d[5])
            temp_raw = self._to_int16(d[6], d[7])
            gx = self._to_int16(d[8], d[9])
            gy = self._to_int16(d[10], d[11])
            gz = self._to_int16(d[12], d[13])

            temp_c = (temp_raw / 340.0) + 36.53

            self.state = MPU6050State(
                ax=ax,
                ay=ay,
                az=az,
                gx=gx,
                gy=gy,
                gz=gz,
                temp_c=temp_c,
            )

            if self.on_changed_fn:
                self.on_changed_fn(self)
        except Exception:
            pass

        return self.state
