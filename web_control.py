# web_control.py

import socket
import time


class WebControlServer:
    MODE_AUTO = "auto"
    MODE_MANUAL = "manual"

    def __init__(
        self,
        port=80,
        get_lux=None,
        get_current_percent=None,
        get_smoothed_percent=None,
        get_pot_percent=None,
        get_brightness_percent=None,
        get_lower_lux=None,
        get_upper_lux=None,
        set_lux_range=None,
        save_brightness_config=None,
        register_reporter=None,
    ):
        self.port = port
        self.get_lux = get_lux
        self.get_current_percent = get_current_percent
        self.get_smoothed_percent = get_smoothed_percent
        self.get_pot_percent = get_pot_percent
        self.get_brightness_percent = get_brightness_percent
        self.get_lower_lux = get_lower_lux
        self.get_upper_lux = get_upper_lux
        self.set_lux_range = set_lux_range
        self.save_brightness_config = save_brightness_config

        self.mode = self.MODE_AUTO
        self.manual_percent = 50

        self.server_socket = None
        self.client_socket = None
        self.client_addr = None

        self.failures = 0
        self.last_error = ""
        self.last_error_time = None
        self.last_save_ok = None

        if register_reporter is not None:
            register_reporter("Web control", self.status_lines, self.error_lines)

    def _record_error(self, message):
        print(message)
        self.failures += 1
        self.last_error = message
        self.last_error_time = int(time.time())

    def start_server(self):
        if self.server_socket is not None:
            return True

        try:
            addr = socket.getaddrinfo("0.0.0.0", self.port)[0][-1]
            self.server_socket = socket.socket()
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(addr)
            self.server_socket.listen(1)
            self.server_socket.setblocking(False)
            print("Web server listening on port", self.port)
            return True
        except Exception as e:
            self._record_error("Web server start failed: {}".format(e))
            self.server_socket = None
            return False

    def update(self):
        if self.server_socket is None:
            return

        try:
            self._accept_client()
            self._read_client()
        except Exception as e:
            self._record_error("Web update failed: {}".format(e))
            self._close_client()

    def _accept_client(self):
        if self.client_socket is not None:
            return

        try:
            client, addr = self.server_socket.accept()
        except OSError:
            return

        self.client_socket = client
        self.client_addr = addr
        self.client_socket.setblocking(False)

    def _read_client(self):
        if self.client_socket is None:
            return

        try:
            data = self.client_socket.recv(512)
        except OSError:
            return

        if not data:
            self._close_client()
            return

        try:
            request = data.decode()
            first_line = request.split("\r\n", 1)[0]
            parts = first_line.split(" ")
            if len(parts) >= 2:
                result = self._handle_path(parts[1])
                if result == "empty":
                    self._send_no_content()
                elif result == "ok":
                    self._send_plain("OK", status="200 OK")
                elif result == "fail":
                    self._send_plain("Save failed", status="500 Internal Server Error")
                else:
                    self._send_page()
            else:
                self._send_page()
        except Exception as e:
            self._record_error("Web request failed: {}".format(e))
            self._send_plain("Bad request", status="400 Bad Request")

        self._close_client()

    def _handle_path(self, path):
        if path.startswith("/set?"):
            self._handle_query(path.split("?", 1)[1])
            return "empty"

        if path.startswith("/cal?"):
            self._handle_query(path.split("?", 1)[1])
            return "empty"

        if path.startswith("/save_brightness"):
            if self.save_brightness_config is None:
                self.last_save_ok = False
                return "fail"

            self.last_save_ok = bool(self.save_brightness_config())
            return "ok" if self.last_save_ok else "fail"

        return "page"

    def _handle_query(self, query):
        pairs = query.split("&")
        lower_lux = None
        upper_lux = None

        for pair in pairs:
            if "=" not in pair:
                continue

            key, value = pair.split("=", 1)

            if key == "mode":
                if value in (self.MODE_AUTO, self.MODE_MANUAL):
                    self.mode = value
            elif key == "value":
                try:
                    self.manual_percent = max(0, min(100, int(value)))
                except Exception:
                    pass
            elif key == "lower_lux":
                try:
                    lower_lux = float(value)
                except Exception:
                    pass
            elif key == "upper_lux":
                try:
                    upper_lux = float(value)
                except Exception:
                    pass

        if (lower_lux is not None or upper_lux is not None) and self.set_lux_range is not None:
            self.set_lux_range(lower_lux=lower_lux, upper_lux=upper_lux)

    def _safe_value(self, callback, default=0.0):
        if callback is None:
            return default

        try:
            return callback()
        except Exception:
            return default

    def _html_page(self):
        lux = self._safe_value(self.get_lux)
        current = self._safe_value(self.get_current_percent)
        smoothed = self._safe_value(self.get_smoothed_percent)
        pot = self._safe_value(self.get_pot_percent)
        brightness = self._safe_value(self.get_brightness_percent)
        lower_lux = self._safe_value(self.get_lower_lux, 2.0)
        upper_lux = self._safe_value(self.get_upper_lux, 150.0)

        auto_checked = "checked" if self.mode == self.MODE_AUTO else ""
        manual_checked = "checked" if self.mode == self.MODE_MANUAL else ""

        return """<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Edge Lit Clock</title>
<style>
body {{
  font-family: sans-serif;
  margin: 1em;
  font-size: 24px;
}}
label {{
  display: block;
  margin: 0.8em 0;
}}
input[type=radio], input[type=checkbox] {{
  transform: scale(1.4);
  margin-right: 0.6em;
}}
input[type=range] {{
  width: 100%;
}}
button, input[type=submit] {{
  font-size: 1em;
  padding: 0.5em 1em;
}}
.button_row {{
  display: flex;
  justify-content: space-between;
  gap: 1em;
  margin: 0.8em 0 1.2em 0;
}}
.button_row button {{
  flex: 1;
}}
.cal_value {{
  font-weight: bold;
}}
.small_text {{
  font-size: 0.8em;
}}
pre {{
  font-size: 0.9em;
  white-space: pre-wrap;
}}
</style>
<script>
function sendSetting(url) {{
  fetch(url, {{cache: "no-store"}}).catch(function() {{}});
}}
function setMode(mode) {{
  sendSetting("/set?mode=" + mode);
}}
function updateSlider(value) {{
  document.getElementById("manual_value").textContent = value + "%";
}}
function applySlider(value) {{
  sendSetting("/set?mode=manual&value=" + value);
}}
function setManualValue(value) {{
  var slider = document.getElementById("manual_slider");
  slider.value = value;
  updateSlider(value);
  applySlider(value);
}}
function updateLuxLabels() {{
  var lower = document.getElementById("lower_lux").value;
  var upper = document.getElementById("upper_lux").value;
  document.getElementById("lower_lux_value").textContent = Number(lower).toFixed(1);
  document.getElementById("upper_lux_value").textContent = Number(upper).toFixed(0);
}}
function applyLuxRange() {{
  updateLuxLabels();
  var lower = document.getElementById("lower_lux").value;
  var upper = document.getElementById("upper_lux").value;
  sendSetting("/cal?lower_lux=" + lower + "&upper_lux=" + upper);
  document.getElementById("save_msg").textContent = "Not saved";
}}
function saveBrightnessConfig() {{
  fetch("/save_brightness", {{cache: "no-store"}})
    .then(function(response) {{
      document.getElementById("save_msg").textContent = response.ok ? "Saved" : "Save failed";
    }})
    .catch(function() {{
      document.getElementById("save_msg").textContent = "Save failed";
    }});
}}
function setStatusVisible(visible) {{
  localStorage.setItem("show_status", visible ? "1" : "0");
  document.getElementById("status_block").style.display = visible ? "block" : "none";
}}
function initPage() {{
  var show = localStorage.getItem("show_status");
  if (show === null) {{
    show = "0";
  }}
  var visible = show === "1";
  document.getElementById("show_status").checked = visible;
  document.getElementById("status_block").style.display = visible ? "block" : "none";
  updateLuxLabels();
}}
</script>
</head>
<body onload="initPage()">
<h1>Edge Lit Clock</h1>
<form action="/set" method="get">
<label>
<input type="radio" name="mode" value="auto" {auto_checked}
 onchange="setMode('auto')">
Ambient sensor
</label>
<label>
<input type="radio" name="mode" value="manual" {manual_checked}
 onchange="setMode('manual')">
Manual slider
</label>
<p>
Manual intensity:
<span id="manual_value">{manual}%</span>
</p>
<input id="manual_slider" type="range" name="value" min="0" max="100" value="{manual}"
 oninput="updateSlider(this.value)"
 onchange="applySlider(this.value)">
<div class="button_row">
<button type="button" onclick="setManualValue(0)">OFF</button>
<button type="button" onclick="setManualValue(100)">MAX</button>
</div>
</form>
<h2>Ambient calibration</h2>
<p class="small_text">Lower lux forces brightness to zero. Upper lux gives full ambient brightness.</p>
<p>
Lower lux:
<span id="lower_lux_value" class="cal_value">{lower_lux:.1f}</span>
</p>
<input id="lower_lux" type="range" min="0" max="10" step="0.1" value="{lower_lux:.1f}"
 oninput="updateLuxLabels()"
 onchange="applyLuxRange()">
<p>
Upper lux:
<span id="upper_lux_value" class="cal_value">{upper_lux:.0f}</span>
</p>
<input id="upper_lux" type="range" min="20" max="200" step="5" value="{upper_lux:.0f}"
 oninput="updateLuxLabels()"
 onchange="applyLuxRange()">
<div class="button_row">
<button type="button" onclick="saveBrightnessConfig()">Save</button>
</div>
<p id="save_msg" class="small_text"></p>
<label>
<input id="show_status" type="checkbox"
 onchange="setStatusVisible(this.checked)">
Show status information
</label>
<div id="status_block">
<h2>Current values</h2>
<pre>
Mode: {mode}
Manual setting: {manual}%
Lux: {lux:.1f}
Lower lux: {lower_lux:.1f}
Upper lux: {upper_lux:.1f}
Ambient current: {current:.1f}%
Ambient smoothed: {smoothed:.1f}%
Pot: {pot:.1f}%
Display brightness: {brightness:.1f}%
</pre>
<p><a href="/">Refresh</a></p>
</div>
</body>
</html>
""".format(
            auto_checked=auto_checked,
            manual_checked=manual_checked,
            manual=self.manual_percent,
            mode=self.mode,
            lux=lux,
            current=current,
            smoothed=smoothed,
            pot=pot,
            brightness=brightness,
            lower_lux=lower_lux,
            upper_lux=upper_lux,
        )

    def _send_all(self, data):
        while data:
            sent = self.client_socket.send(data)
            if sent <= 0:
                raise OSError("socket send failed")
            data = data[sent:]

    def _send_no_content(self):
        header = (
            "HTTP/1.1 204 No Content\r\n"
            "Connection: close\r\n"
            "Content-Length: 0\r\n"
            "\r\n"
        )
        self._send_all(header.encode())

    def _send_page(self):
        body = self._html_page().encode()
        header = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/html\r\n"
            "Connection: close\r\n"
            "Content-Length: {}\r\n"
            "\r\n"
        ).format(len(body)).encode()
        self._send_all(header)
        self._send_all(body)

    def _send_plain(self, text, status="400 Bad Request"):
        body = text.encode()
        header = (
            "HTTP/1.1 {}\r\n"
            "Content-Type: text/plain\r\n"
            "Connection: close\r\n"
            "Content-Length: {}\r\n"
            "\r\n"
        ).format(status, len(body)).encode()
        try:
            self._send_all(header)
            self._send_all(body)
        except Exception:
            pass

    def _close_client(self):
        if self.client_socket is not None:
            try:
                self.client_socket.close()
            except Exception:
                pass

        self.client_socket = None
        self.client_addr = None

    def stop(self):
        self._close_client()

        if self.server_socket is not None:
            try:
                self.server_socket.close()
            except Exception:
                pass

        self.server_socket = None

    def is_manual(self):
        return self.mode == self.MODE_MANUAL

    def source_percent(self, ambient_percent):
        if self.is_manual():
            return self.manual_percent

        return ambient_percent

    def status_lines(self):
        return [
            " Server active: {}".format(self.server_socket is not None),
            " Client active: {}".format(self.client_socket is not None),
            " Mode: {}".format(self.mode),
            " Manual percent: {}".format(self.manual_percent),
            " Last save ok: {}".format(self.last_save_ok),
        ]

    def error_lines(self):
        return [
            " Failures: {}".format(self.failures),
            " Last: {}".format(self.last_error),
            " Last time: @ts:{}".format(self.last_error_time),
        ]
