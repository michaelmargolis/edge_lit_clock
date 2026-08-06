# Modified 2026-07-17 18:01:58 UTC: explicit time and leased atomic test_digit TCP commands.
from time import sleep_ms, ticks_ms, ticks_diff
from machine import Pin, ADC

from simple_scheduler import SimpleScheduler
from led_digits_driver import LedDigitsDriver
from encode_time import encode_time
from ambient_light_sensor import AmbientLightSensor
from clock_network import ClockNetwork
from wifi_config import WifiConfig
from wifi_setup import WifiSetupPortal
from time_utils import TimeUtils
from system_status import SystemStatus
from web_control import WebControlServer
from encode_time import MINUTES_UNITS, MINUTES_TENS, HOURS_UNITS, HOURS_TENS_MAP


POT_PIN = 1
INDICATOR_PIN = 4

NETWORK_MS = 20
WIFI_RETRY_MS = 30000
NTP_TASK_MS = 5000
BRIGHTNESS_MS = 100
CLOCK_MS = 1000
STATUS_MS = 1000
FATAL_FLASH_MS = 500
TEST_DIGIT_TIMEOUT_MS = 2000

UTC_OFFSET_HOURS = 0
DST_REGION = "UK"
SHOW_24HR_TIME = True

status = SystemStatus()
show_lux = False
fatal_led_on = False
pot_percent = 0.0
test_digit_last_ms = None


def make_driver():
    return LedDigitsDriver(
        encoder=encode_time,
        sck_pin=7,
        mosi_pin=9,
        le_pin=44,
        stp_oe_pin=43,
        indicator_pin=INDICATOR_PIN,
        register_reporter=status.register_reporter,
    )


def update_indicator_status(driver, net, time_util, sched):
    if sched.is_fatal():
        return

    if not net.wlan.isconnected():
        driver.set_status("not connected")
    elif time_util.is_time_stale():
        driver.set_status("not synced")
    else:
        driver.set_status("synced")


def help_text():
    lines = [
        "Commands:",
        " status show status report",
        " error show error report",
        " errors show cached scheduler exceptions",
        " errors clear clear cached scheduler exceptions",
        " help show this help",
        " lux toggle lux messages",
        " lux on enable lux messages",
        " lux off disable lux messages",
        " cycle run digit cycle test",
        " time HH:MM display a test time, e.g. time 12:31",
        " test_digit D,I display digit D at intensity I, e.g. test_digit 8,38",
    ]
    return "\r\n".join(lines)


def process_tcp_command(line, net, driver, sched):
    global show_lux, test_digit_last_ms

    line = line.strip()
    if not line:
        return

    print("Application received:", line)

    if line == "status":
        net.send(status.as_text())

    elif line == "error":
        net.send(status.errors_as_text())

    elif line == "errors":
        net.send(sched.exception_reports_text())

    elif line == "errors clear":
        count = sched.clear_exception_reports()
        net.send("Cleared {} cached exception reports".format(count))

    elif line == "help":
        net.send(help_text())

    elif line == "lux":
        show_lux = not show_lux
        net.send("Lux display: {}".format("on" if show_lux else "off"))

    elif line == "lux on":
        show_lux = True
        net.send("Lux display: on")

    elif line == "lux off":
        show_lux = False
        net.send("Lux display: off")

    elif line == "cycle":
        net.send("Starting digit cycle")
        cycle_test(driver)
        net.send("Digit cycle complete")

    elif line.startswith("time "):
        time_string = line[5:].strip()
        if not time_string:
            net.send("Invalid time: missing time argument")
            return

        try:
            if driver.display_time(time_string):
                test_digit_last_ms = None
                print("Displayed:", time_string)
                net.send("Displayed: {}".format(time_string))
            else:
                net.send("Display write failed")
        except ValueError as e:
            print("Invalid time:", e)
            net.send("Invalid time: {}".format(e))

    elif line.startswith("test_digit "):
        arguments = line[11:].strip()
        parts = arguments.split(",")

        if len(parts) != 2:
            net.send("Invalid test_digit: expected test_digit D,I")
            return

        try:
            digit = int(parts[0].strip())
            intensity = int(parts[1].strip())
        except ValueError:
            net.send("Invalid test_digit: digit and intensity must be integers")
            return

        if digit < 0 or digit > 9:
            net.send("Invalid test_digit: digit must be 0 to 9")
            return

        if intensity < 0 or intensity > 100:
            net.send("Invalid test_digit: intensity must be 0 to 100")
            return

        leds = []
        if digit in (1, 2):
            leds.append(HOURS_TENS_MAP[digit])
        leds.append(HOURS_UNITS + digit)
        if digit <= 5:
            leds.append(MINUTES_TENS + digit)
        leds.append(MINUTES_UNITS + digit)

        test_digit_last_ms = ticks_ms()
        brightness_ok = driver.set_brightness(intensity)
        display_ok = driver.write_leds(tuple(leds))

        if brightness_ok and display_ok:
            print("Test digit {} at {}%".format(digit, intensity))
            net.send("Test digit {} at {}%".format(digit, intensity))
        else:
            net.send("Test digit write failed")

    else:
        net.send("Unknown command: {}".format(line))


def app_status_lines():
    return [
        " Pot percent: {:.1f}".format(pot_percent),
        " Lux messages: {}".format(show_lux),
        " Test digit active: {}".format(test_digit_last_ms is not None),
    ]


def cycle_test(driver):
    CYCLE_ON_MS = 500
    CYCLE_OFF_MS = 150

    for digit in range(10):
        leds = []

        if digit in (1, 2):
            leds.append(HOURS_TENS_MAP[digit])

        leds.append(HOURS_UNITS + digit)

        if digit <= 5:
            leds.append(MINUTES_TENS + digit)

        leds.append(MINUTES_UNITS + digit)

        driver.write_leds(tuple(leds))
        sleep_ms(CYCLE_ON_MS)
        driver.clear()
        sleep_ms(CYCLE_OFF_MS)


def show_ip_octet(driver, ip_address, duration_ms=2000):
    """Show the final IPv4 octet for a short time after Wi-Fi connects."""
    try:
        parts = ip_address.split(".")
        if len(parts) != 4:
            raise ValueError("expected four IPv4 fields")

        octet = int(parts[3])
        if octet < 0 or octet > 255:
            raise ValueError("final field outside 0 to 255")

        print(
            "Displaying IP suffix {:03d} for {} ms".format(
                octet,
                duration_ms,
            )
        )

        if not driver.display_octet(octet):
            return False

        sleep_ms(duration_ms)
        return True

    except (ValueError, IndexError) as e:
        print("Unable to display IP address '{}': {}".format(ip_address, e))
        return False


def main():
    global fatal_led_on, pot_percent, test_digit_last_ms

    status.register_reporter("Application", app_status_lines)

    pot = ADC(Pin(POT_PIN))
    pot.atten(ADC.ATTN_11DB)

    driver = make_driver()
    driver.set_brightness(50)
    driver.set_status("not connected")
    driver.display_time("0:00")

    wifi_config = WifiConfig()
    if not wifi_config.load():
        print(wifi_config.last_error)
        WifiSetupPortal(wifi_config).run()

    net = ClockNetwork(
        ssid=wifi_config.ssid,
        password=wifi_config.password,
        hostname="edge-clock",
        port=2323,
        register_reporter=status.register_reporter,
    )

    ambient_sensor = AmbientLightSensor(register_reporter=status.register_reporter)

    web = WebControlServer(
        get_lux=ambient_sensor.get_lux,
        get_current_percent=ambient_sensor.get_current_percent,
        get_smoothed_percent=ambient_sensor.get_smoothed_percent,
        get_pot_percent=lambda: pot_percent,
        get_brightness_percent=lambda: driver.brightness_percent,
        get_lower_lux=ambient_sensor.get_lower_lux,
        get_upper_lux=ambient_sensor.get_upper_lux,
        get_lower_percent=ambient_sensor.get_lower_percent,
        get_upper_percent=ambient_sensor.get_upper_percent,
        set_lux_range=ambient_sensor.set_lux_range,
        save_brightness_config=ambient_sensor.save_config,
        initial_mode=ambient_sensor.get_saved_mode(),
        initial_manual_percent=ambient_sensor.get_saved_manual_percent(),
        register_reporter=status.register_reporter,
    )

    time_util = TimeUtils(register_reporter=status.register_reporter)

    sched = SimpleScheduler(
        max_exceptions=5,
        register_reporter=status.register_reporter,
    )

    driver.set_brightness(50)
    driver.set_status("not connected")
    driver.display_time("0:00")

    if net.connect_wifi(timeout_s=15):
        driver.set_status("not synced")

        ip = net.ip_address()
        show_ip_octet(driver, ip, duration_ms=2000)
        driver.display_time("0:00")

        net.start_server()
        web.start_server()
    else:
        print("Initial Wi-Fi connection failed")
        driver.set_status("not connected")

    net.start_server()
    web.start_server()
    update_indicator_status(driver, net, time_util, sched)

    print("Connect using:")
    print("  nc {} 2323".format(net.ip_address()))
    print("Web UI:")
    print("  http://{}/".format(net.ip_address()))
    print("Then type lines such as:")
    print("  time 12:31")
    print("  test_digit 8,38")
    print("Or type 'status' for the status report")
    print("type 'error' for the error report")
    print("type 'help' for more help")

    def wifi_task():
        if not net.wlan.isconnected():
            net.ensure_wifi(timeout_s=5)

        if net.wlan.isconnected():
            if net.server_socket is None:
                net.start_server()

            if web.server_socket is None:
                web.start_server()

    def ntp_task():
        if net.wlan.isconnected():
            time_util.resync_time()

    def network_task():
        net.update()
        web.update()

        while net.has_line():
            process_tcp_command(net.get_line(), net, driver, sched)

    def brightness_task():
        global pot_percent, test_digit_last_ms

        if test_digit_last_ms is not None:
            if ticks_diff(ticks_ms(), test_digit_last_ms) <= TEST_DIGIT_TIMEOUT_MS:
                return
            test_digit_last_ms = None

        adc = pot.read_u16()
        pot_scale = adc / 65535
        pot_percent = pot_scale * 100

        ambient_percent = ambient_sensor.update()
        brightness = web.source_percent(ambient_percent) * pot_scale
        driver.set_brightness(brightness)

    def clock_task():
        if test_digit_last_ms is not None:
            if ticks_diff(ticks_ms(), test_digit_last_ms) <= TEST_DIGIT_TIMEOUT_MS:
                return

        if not time_util.has_valid_time():
            if driver.displayed_time != "0:00":
                driver.display_time("0:00")
            return

        snapshot = time_util.get_time_string(
            utc_offset_hours=UTC_OFFSET_HOURS,
            dst_region=DST_REGION,
            is_24hr=SHOW_24HR_TIME,
        )

        display_time = snapshot.split(".")[0]
        hour_text, minute_text = display_time.split(":", 1)
        # The clock has no valid zero panel in the tens-of-hours position.
        # Convert conventional times such as 00:05 and 09:30 to 0:05 and 9:30.
        hour_text = str(int(hour_text))
        display_time = "{}:{}".format(hour_text, minute_text)

        if display_time != driver.displayed_time:
            print("updating clock with:", display_time)
            driver.display_time(display_time)

    def status_task():
        update_indicator_status(driver, net, time_util, sched)

    def lux_task():
        if show_lux and net.is_connected():
            net.send(
                "Lux={:.1f} Current={:.1f}% Smoothed={:.1f}% "
                "Scaled={:.1f}%".format(
                    ambient_sensor.get_lux(),
                    ambient_sensor.get_current_percent(),
                    ambient_sensor.get_smoothed_percent(),
                    driver.brightness_percent,
                )
            )

    def fatal_flash_task():
        global fatal_led_on

        if not sched.is_fatal():
            return

        fatal_led_on = not fatal_led_on

        if fatal_led_on:
            driver.set_indicator_color((255, 0, 0))
            driver.indicator_status = "scheduler fatal"
        else:
            driver.indicator_off()

    sched.add_periodic(NETWORK_MS, network_task)
    sched.add_periodic(WIFI_RETRY_MS, wifi_task)
    sched.add_periodic(NTP_TASK_MS, ntp_task)
    sched.add_periodic(BRIGHTNESS_MS, brightness_task)
    sched.add_periodic(CLOCK_MS, clock_task)
    sched.add_periodic(STATUS_MS, status_task)
    sched.add_periodic(STATUS_MS, lux_task)
    sched.add_periodic(FATAL_FLASH_MS, fatal_flash_task)

    while True:
        sched.run_due()
        sleep_ms(10)


main()
