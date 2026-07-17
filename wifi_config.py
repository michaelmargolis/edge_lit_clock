# wifi_config.py

import os


class WifiConfig:
    DEFAULT_FILE = "wifi.txt"
    SETUP_REQUEST_FILE = "wifi_setup.req"

    def __init__(self, filename=DEFAULT_FILE):
        self.filename = filename
        self.ssid = ""
        self.password = ""
        self.last_error = ""

    def load(self):
        self.ssid = ""
        self.password = ""
        self.last_error = ""

        try:
            values = {}
            with open(self.filename, "r") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, value = line.split("=", 1)
                    values[key.strip().lower()] = value.strip()

            self.ssid = values.get("ssid", "")
            self.password = values.get("password", "")

            if not self.ssid:
                self.last_error = "Wi-Fi SSID is missing"
                return False

            return True
        except OSError:
            self.last_error = "{} not found".format(self.filename)
            return False
        except Exception as e:
            self.last_error = "Wi-Fi config load failed: {}".format(e)
            return False


    def request_setup_after_reset(self, failed_ssid=""):
        """Record a one-shot setup request for the next hard boot."""
        try:
            with open(self.SETUP_REQUEST_FILE, "w") as f:
                f.write(str(failed_ssid or ""))
            return True
        except Exception as e:
            self.last_error = "Unable to request Wi-Fi setup: {}".format(e)
            return False

    def consume_setup_request(self):
        """Return the failed SSID for a pending setup request, or None."""
        try:
            with open(self.SETUP_REQUEST_FILE, "r") as f:
                failed_ssid = f.read()
        except OSError:
            return None
        except Exception as e:
            self.last_error = "Unable to read Wi-Fi setup request: {}".format(e)
            return None

        try:
            os.remove(self.SETUP_REQUEST_FILE)
        except OSError:
            pass

        return failed_ssid

    def save(self, ssid, password):
        ssid = str(ssid).strip()
        password = str(password)

        if not ssid:
            self.last_error = "SSID cannot be empty"
            return False

        temp_file = self.filename + ".tmp"

        try:
            with open(temp_file, "w") as f:
                f.write("ssid={}\n".format(ssid))
                f.write("password={}\n".format(password))

            try:
                os.remove(self.filename)
            except OSError:
                pass

            os.rename(temp_file, self.filename)
            self.ssid = ssid
            self.password = password
            self.last_error = ""
            return True
        except Exception as e:
            self.last_error = "Wi-Fi config save failed: {}".format(e)
            try:
                os.remove(temp_file)
            except OSError:
                pass
            return False
