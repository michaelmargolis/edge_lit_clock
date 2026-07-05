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
        register_reporter=None,
    ):
        self.port = port

        self.get_lux = get_lux
        self.get_current_percent = get_current_percent
        self.get_smoothed_percent = get_smoothed_percent
        self.get_pot_percent = get_pot_percent
        self.get_brightness_percent = get_brightness_percent

        self.mode = self.MODE_AUTO
        self.manual_percent = 50

        self.server_socket = None
        self.client_socket = None
        self.client_addr = None

        self.failures = 0
        self.last_error = ""
        self.last_error_time = None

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
                self._handle_path(parts[1])

            self._send_page()

        except Exception as e:
            self._record_error("Web request failed: {}".format(e))
            self._send_plain("Bad request")

        self._close_client()

    def _handle_path(self, path):
        if path.startswith("/set?"):
            self._handle_query(path.split("?", 1)[1])

    def _handle_query(self, query):
        pairs = query.split("&")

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
    font-size: 18px;
}}
label {{
    display: block;
    margin: 0.8em 0;
}}
input[type=radio] {{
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
pre {{
    font-size: 0.9em;
    white-space: pre-wrap;
}}
</style>
<script>
function setMode(mode) {{
    window.location.href = "/set?mode=" + mode;
}}

function updateSlider(value) {{
    document.getElementById("manual_value").textContent = value + "%";
}}

function applySlider(value) {{
    window.location.href = "/set?mode=manual&value=" + value;
}}

function setStatusVisible(visible) {{
    localStorage.setItem("show_status", visible ? "1" : "0");
    document.getElementById("status_block").style.display = visible ? "block" : "none";
}}

function initPage() {{
    var show = localStorage.getItem("show_status");
    if (show === null) {{
        show = "1";
    }}

    var visible = show === "1";
    document.getElementById("show_status").checked = visible;
    document.getElementById("status_block").style.display = visible ? "block" : "none";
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

<input type="range" name="value" min="0" max="100" value="{manual}"
       oninput="updateSlider(this.value)"
       onchange="applySlider(this.value)">

<label>
<input id="show_status" type="checkbox"
       onchange="setStatusVisible(this.checked)">
Show status information
</label>
</form>

<div id="status_block">
<h2>Current values</h2>
<pre>
Mode: {mode}
Manual setting: {manual}%
Lux: {lux:.1f}
Ambient current: {current:.1f}%
Ambient smoothed: {smoothed:.1f}%
Pot: {pot:.1f}%
Display brightness: {brightness:.1f}%
</pre>
</div>

<p><a href="/">Refresh</a></p>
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
        )

    def _send_page(self):
        html = self._html_page()
        header = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/html\r\n"
            "Connection: close\r\n"
            "Content-Length: {}\r\n"
            "\r\n"
        ).format(len(html))

        self.client_socket.send(header.encode())
        self.client_socket.send(html.encode())

    def _send_plain(self, text):
        header = (
            "HTTP/1.1 400 Bad Request\r\n"
            "Content-Type: text/plain\r\n"
            "Connection: close\r\n"
            "Content-Length: {}\r\n"
            "\r\n"
        ).format(len(text))

        try:
            self.client_socket.send(header.encode())
            self.client_socket.send(text.encode())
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
            "  Server active: {}".format(self.server_socket is not None),
            "  Client active: {}".format(self.client_socket is not None),
            "  Mode: {}".format(self.mode),
            "  Manual percent: {}".format(self.manual_percent),
        ]

    def error_lines(self):
        return [
            "  Failures: {}".format(self.failures),
            "  Last: {}".format(self.last_error),
            "  Last time: @ts:{}".format(self.last_error_time),
        ]
