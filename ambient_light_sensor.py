from machine import I2C, Pin
import time
import math


class AmbientLightSensor:
    DEFAULT_I2C_ID = 0
    DEFAULT_SDA_PIN = 5
    DEFAULT_SCL_PIN = 6
    DEFAULT_I2C_FREQ = 100000

    VEML7700_ADDR = 0x10
    REG_ALS_CONF = 0x00
    REG_ALS_DATA = 0x04

    ALS_GAIN_X2 = 0b01 << 11
    ALS_IT_800MS = 0b0011 << 6
    LUX_PER_COUNT = 0.0036

    DEFAULT_CONFIG_FILE = "brightness_config.txt"

    def __init__(
        self,
        i2c=None,
        lower_lux=2.0,
        upper_lux=150.0,
        lower_percent=0.0,
        upper_percent=100.0,
        transition_time_s=5.0,
        i2c_id=DEFAULT_I2C_ID,
        sda_pin=DEFAULT_SDA_PIN,
        scl_pin=DEFAULT_SCL_PIN,
        i2c_freq=DEFAULT_I2C_FREQ,
        config_file=DEFAULT_CONFIG_FILE,
        register_reporter=None,
    ):
        self.available = False
        self.i2c = None
        self.owns_i2c = False

        self.config_file = config_file
        self.lower_lux = float(lower_lux)
        self.upper_lux = float(upper_lux)
        self.lower_percent = float(lower_percent)
        self.upper_percent = float(upper_percent)
        self.saved_mode = "auto"
        self.saved_manual_percent = 50
        self.transition_time_s = transition_time_s

        self.lux = 0.0
        self.current_percent = 0.0
        self.smoothed_percent = 0.0
        self.last_update_ms = None

        self.failures = 0
        self.last_error = ""
        self.last_error_time = None

        if register_reporter is not None:
            register_reporter("Ambient sensor", self.status_lines, self.error_lines)

        self.load_config()

        try:
            if i2c is None:
                self.i2c = I2C(
                    i2c_id,
                    sda=Pin(sda_pin),
                    scl=Pin(scl_pin),
                    freq=i2c_freq,
                )
                self.owns_i2c = True
            else:
                self.i2c = i2c

            self._write_reg16(self.REG_ALS_CONF, self.ALS_GAIN_X2 | self.ALS_IT_800MS)
            time.sleep(1)
            self.available = True
        except Exception as e:
            self._record_error("Sensor init failed: {}".format(e))
            self.available = False

    def _record_error(self, message):
        print(message)
        self.failures += 1
        self.last_error = message
        self.last_error_time = int(time.time())

    def _write_reg16(self, reg, value):
        data = bytes([value & 0xFF, (value >> 8) & 0xFF])
        self.i2c.writeto_mem(self.VEML7700_ADDR, reg, data)

    def _read_reg16(self, reg):
        data = self.i2c.readfrom_mem(self.VEML7700_ADDR, reg, 2)
        return data[0] | (data[1] << 8)

    def read_lux(self):
        if not self.available:
            return self.lux

        raw = self._read_reg16(self.REG_ALS_DATA)
        return raw * self.LUX_PER_COUNT

    def set_lux_range(self, lower_lux=None, upper_lux=None,
                      lower_percent=None, upper_percent=None):
        lower = self.lower_lux if lower_lux is None else float(lower_lux)
        upper = self.upper_lux if upper_lux is None else float(upper_lux)
        low_pct = self.lower_percent if lower_percent is None else float(lower_percent)
        high_pct = self.upper_percent if upper_percent is None else float(upper_percent)

        lower = max(0.0, min(10.0, lower))
        upper = max(20.0, min(200.0, upper))
        low_pct = max(0.0, min(100.0, low_pct))
        high_pct = max(0.0, min(100.0, high_pct))

        if upper <= lower:
            upper = lower + 1.0
        if high_pct < low_pct:
            high_pct = low_pct

        self.lower_lux = lower
        self.upper_lux = upper
        self.lower_percent = low_pct
        self.upper_percent = high_pct
        return (
            self.lower_lux,
            self.upper_lux,
            self.lower_percent,
            self.upper_percent,
        )

    def get_lower_lux(self):
        return self.lower_lux

    def get_upper_lux(self):
        return self.upper_lux

    def get_lower_percent(self):
        return self.lower_percent

    def get_upper_percent(self):
        return self.upper_percent

    def get_saved_mode(self):
        return self.saved_mode

    def get_saved_manual_percent(self):
        return self.saved_manual_percent

    def load_config(self):
        try:
            values = {}
            with open(self.config_file, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()

            self.set_lux_range(
                lower_lux=values.get("lower_lux", self.lower_lux),
                upper_lux=values.get("upper_lux", self.upper_lux),
                lower_percent=values.get("lower_percent", self.lower_percent),
                upper_percent=values.get("upper_percent", self.upper_percent),
            )

            mode = values.get("mode", self.saved_mode)
            if mode in ("auto", "manual"):
                self.saved_mode = mode

            manual = int(values.get("manual_percent", self.saved_manual_percent))
            self.saved_manual_percent = max(0, min(100, manual))
        except OSError:
            pass
        except Exception as e:
            self._record_error("Brightness config load failed: {}".format(e))

    def save_config(self, mode=None, manual_percent=None):
        try:
            if mode in ("auto", "manual"):
                self.saved_mode = mode
            if manual_percent is not None:
                manual = int(manual_percent)
                self.saved_manual_percent = max(0, min(100, manual))

            with open(self.config_file, "w") as f:
                f.write("mode={}\n".format(self.saved_mode))
                f.write("manual_percent={}\n".format(self.saved_manual_percent))
                f.write("lower_lux={:.1f}\n".format(self.lower_lux))
                f.write("lower_percent={:.1f}\n".format(self.lower_percent))
                f.write("upper_lux={:.1f}\n".format(self.upper_lux))
                f.write("upper_percent={:.1f}\n".format(self.upper_percent))
            return True
        except Exception as e:
            self._record_error("Brightness config save failed: {}".format(e))
            return False

    def _lux_to_perceived_percent(self, lux):
        if lux < self.lower_lux:
            return 0.0

        if lux >= self.upper_lux:
            return self.upper_percent

        if lux == self.lower_lux:
            return self.lower_percent

        if self.lower_lux > 0.0:
            p = math.log(lux / self.lower_lux) / math.log(
                self.upper_lux / self.lower_lux
            )
        else:
            span = self.upper_lux - self.lower_lux
            p = math.log1p(9.0 * (lux - self.lower_lux) / span) / math.log1p(9.0)

        percent = self.lower_percent + p * (
            self.upper_percent - self.lower_percent
        )
        return max(0.0, min(100.0, percent))

    def update(self):
        now_ms = time.ticks_ms()

        try:
            if self.available:
                self.lux = self.read_lux()

            self.current_percent = self._lux_to_perceived_percent(self.lux)

            if self.last_update_ms is None:
                self.smoothed_percent = self.current_percent
                self.last_update_ms = now_ms
                return self.smoothed_percent

            dt_ms = time.ticks_diff(now_ms, self.last_update_ms)
            self.last_update_ms = now_ms
            dt_s = dt_ms / 1000.0

            max_change = 100.0 * dt_s / self.transition_time_s

            if self.current_percent > self.smoothed_percent:
                self.smoothed_percent = min(
                    self.smoothed_percent + max_change,
                    self.current_percent,
                )
            else:
                self.smoothed_percent = max(
                    self.smoothed_percent - max_change,
                    self.current_percent,
                )
        except Exception as e:
            self._record_error("Sensor update failed: {}".format(e))

        return self.smoothed_percent

    def get_lux(self):
        return self.lux

    def get_current_percent(self):
        return self.current_percent

    def get_smoothed_percent(self):
        return self.smoothed_percent

    def status_lines(self):
        return [
            " Available: {}".format(self.available),
            " Lux: {:.1f}".format(self.lux),
            " Lower lux: {:.1f}".format(self.lower_lux),
            " Lower intensity: {:.1f}%".format(self.lower_percent),
            " Upper lux: {:.1f}".format(self.upper_lux),
            " Upper intensity: {:.1f}%".format(self.upper_percent),
            " Saved mode: {}".format(self.saved_mode),
            " Saved manual: {}%".format(self.saved_manual_percent),
            " Current: {:.1f}".format(self.current_percent),
            " Smoothed: {:.1f}".format(self.smoothed_percent),
        ]

    def error_lines(self):
        return [
            " Failures: {}".format(self.failures),
            " Last: {}".format(self.last_error),
            " Last time: @ts:{}".format(self.last_error_time),
        ]
