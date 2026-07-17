# wifi_setup.py

import network
import socket
import time
from machine import reset


class WifiSetupPortal:
    def __init__(self, config, failed_ssid=None, port=80):
        self.config = config
        self.failed_ssid = failed_ssid or ""
        self.port = port
        self.ap = network.WLAN(network.AP_IF)
        self.server_socket = None
        self.ap_name = self._make_ap_name()

    def _make_ap_name(self):
        sta = network.WLAN(network.STA_IF)
        try:
            sta.active(True)
            mac = sta.config("mac")
            suffix = "{:02X}{:02X}".format(mac[-2], mac[-1])
        except Exception:
            suffix = "0000"
        return "edge-lit-clock-{}".format(suffix)

    def _start_ap(self):
        sta = network.WLAN(network.STA_IF)
        try:
            sta.disconnect()
        except Exception:
            pass
        try:
            sta.active(False)
        except Exception:
            pass

        try:
            self.ap.active(False)
        except Exception:
            pass

        self.ap.active(True)

        try:
            self.ap.config(essid=self.ap_name, security=0)
        except Exception:
            try:
                self.ap.config(essid=self.ap_name, authmode=0)
            except Exception:
                self.ap.config(essid=self.ap_name)

        for _ in range(40):
            if self.ap.active():
                break
            time.sleep_ms(100)

        print("Wi-Fi setup AP active:", self.ap_name)
        print("Open http://{}/".format(self.ap.ifconfig()[0]))

    def _start_server(self):
        addr = socket.getaddrinfo("0.0.0.0", self.port)[0][-1]
        self.server_socket = socket.socket()
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind(addr)
        self.server_socket.listen(1)

    @staticmethod
    def _url_decode(value):
        value = value.replace("+", " ")
        out = bytearray()
        i = 0
        while i < len(value):
            if value[i] == "%" and i + 2 < len(value):
                try:
                    out.append(int(value[i + 1:i + 3], 16))
                    i += 3
                    continue
                except Exception:
                    pass
            out.extend(value[i].encode())
            i += 1
        try:
            return out.decode("utf-8")
        except Exception:
            return out.decode()

    def _read_request(self, client):
        client.settimeout(2)
        data = b""
        header_end = -1
        content_length = 0

        while len(data) < 4096:
            chunk = client.recv(512)
            if not chunk:
                break
            data += chunk

            if header_end < 0:
                header_end = data.find(b"\r\n\r\n")
                if header_end >= 0:
                    try:
                        headers = data[:header_end].decode("utf-8")
                    except Exception:
                        headers = data[:header_end].decode()
                    for line in headers.split("\r\n"):
                        if line.lower().startswith("content-length:"):
                            try:
                                content_length = int(line.split(":", 1)[1].strip())
                            except Exception:
                                content_length = 0
                            break

            if header_end >= 0 and len(data) >= header_end + 4 + content_length:
                break

        return data

    def _parse_form(self, request):
        header_end = request.find(b"\r\n\r\n")
        if header_end < 0:
            return None, None

        try:
            body = request[header_end + 4:].decode("utf-8")
        except Exception:
            body = request[header_end + 4:].decode()
        values = {}
        for pair in body.split("&"):
            if "=" not in pair:
                continue
            key, value = pair.split("=", 1)
            values[key] = self._url_decode(value)

        return values.get("ssid"), values.get("password", "")

    @staticmethod
    def _escape_html(text):
        return (
            str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    def _page(self, message="", error=False):
        if self.failed_ssid:
            intro = (
                "<p>Unable to connect to <strong>{}</strong>.</p>"
                "<p>Check the password or enter details below to connect "
                "to a different access point.</p>"
            ).format(self._escape_html(self.failed_ssid))
        else:
            intro = (
                "<p>No valid Wi-Fi configuration was found.</p>"
                "<p>Enter the wireless network details below.</p>"
            )

        message_html = ""
        if message:
            cls = "error" if error else "message"
            message_html = '<p class="{}">{}</p>'.format(
                cls, self._escape_html(message)
            )

        return """<!doctype html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Edge-lit Clock Setup</title>
<style>
body {{ font-family: sans-serif; margin: 1em; font-size: 24px; }}
label {{ display: block; margin: 1em 0; }}
input {{ box-sizing: border-box; width: 100%; font-size: 1em; padding: 0.45em; }}
button {{ width: 100%; font-size: 1em; padding: 0.6em; }}
.small {{ font-size: 0.75em; }}
.message {{ font-weight: bold; }}
.error {{ color: #a00000; font-weight: bold; }}
</style>
</head>
<body>
<h1>Edge-lit Clock Setup</h1>
{intro}
{message}
<form id="wifi-form" method="post" action="/save">
<label>SSID
<input id="ssid" name="ssid" value="{ssid_value}" autocomplete="off" required>
</label>
<label>Password
<input id="password" name="password" type="password" autocomplete="new-password">
</label>
<button id="submit-button" type="submit">Save and Reboot</button>
<p id="submit-status" class="message" hidden></p>
</form>
<p class="small">Setup access point: {ap_name}</p>
<script>
(function () {{
  var form = document.getElementById("wifi-form");
  var ssidInput = document.getElementById("ssid");
  var passwordInput = document.getElementById("password");
  var button = document.getElementById("submit-button");
  var status = document.getElementById("submit-status");

  form.addEventListener("submit", function (event) {{
    event.preventDefault();

    var ssid = ssidInput.value.trim();
    if (!ssid) {{
      ssidInput.focus();
      return;
    }}

    status.textContent = 'Attempting to connect to "' + ssid + '"...';
    status.hidden = false;
    button.disabled = true;
    button.textContent = "Please wait...";
    ssidInput.readOnly = true;
    passwordInput.readOnly = true;

    // Give the browser time to paint the status before navigation begins.
    setTimeout(function () {{ form.submit(); }}, 150);
  }});
}})();
</script>
</body>
</html>""".format(
            intro=intro,
            message=message_html,
            ap_name=self._escape_html(self.ap_name),
            ssid_value=self._escape_html(self.failed_ssid),
        )

    @staticmethod
    def _send_response(client, status, content_type, body):
        body_bytes = body.encode("utf-8")
        header = (
            "HTTP/1.1 {}\r\n"
            "Content-Type: {}; charset=utf-8\r\n"
            "Cache-Control: no-store\r\n"
            "Connection: close\r\n"
            "Content-Length: {}\r\n\r\n"
        ).format(status, content_type, len(body_bytes))
        data = header.encode("utf-8") + body_bytes
        while data:
            sent = client.send(data)
            if not sent:
                break
            data = data[sent:]

    def run(self):
        self._start_ap()
        self._start_server()

        while True:
            client = None
            try:
                client, _ = self.server_socket.accept()
                request = self._read_request(client)
                first_line_bytes = request.split(b"\r\n", 1)[0]
                try:
                    first_line = first_line_bytes.decode("utf-8")
                except Exception:
                    first_line = first_line_bytes.decode()
                parts = first_line.split(" ")
                method = parts[0] if parts else "GET"
                path = parts[1] if len(parts) > 1 else "/"

                if method == "POST" and path == "/save":
                    ssid, password = self._parse_form(request)
                    if ssid is None or not ssid.strip():
                        self._send_response(
                            client,
                            "400 Bad Request",
                            "text/html",
                            self._page("SSID cannot be empty.", error=True),
                        )
                    elif self.config.save(ssid, password):
                        self._send_response(
                            client,
                            "200 OK",
                            "text/html",
                            self._page('Attempting to connect to "{}"... Rebooting.'.format(ssid)),
                        )
                        time.sleep(1)
                        reset()
                    else:
                        self._send_response(
                            client,
                            "500 Internal Server Error",
                            "text/html",
                            self._page(self.config.last_error, error=True),
                        )
                else:
                    self._send_response(client, "200 OK", "text/html", self._page())
            except Exception as e:
                print("Wi-Fi setup request failed:", e)
            finally:
                if client is not None:
                    try:
                        client.close()
                    except Exception:
                        pass
