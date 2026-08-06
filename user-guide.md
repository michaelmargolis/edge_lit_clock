# Edge Lit Clock User Guide

## What the clock does

The clock obtains the correct time through Wi-Fi, automatically adjusts the display for room lighting, and lets you limit or manually control brightness from a web browser.

## First-time Wi-Fi setup

When the clock has no valid Wi-Fi details, it creates its own temporary open wireless network.

1. Power on the clock.
2. Wait for a network named similar to this to appear:

   ```text
   edge-lit-clock-XXXX
   ```

3. Connect your phone, tablet or computer to that network. It is intentionally open and does not require a password.
4. Open a web browser and go to:

   ```text
   http://192.168.4.1/
   ```

5. Enter the SSID (network name) and password of the Wi-Fi network the clock should use.
6. Press **Save and Reboot**.

The page will show:

```text
Attempting to connect to "your network name"...
```

The clock saves the details and restarts. Your device will then disconnect from the temporary clock network. Reconnect your phone or computer to its normal Wi-Fi network.

The clock currently requires a 2.4 GHz Wi-Fi network supported by the ESP32S3. A combined 2.4/5 GHz router SSID will usually work provided the router allows 2.4 GHz devices.

## If the Wi-Fi connection fails

If the clock cannot connect using the saved details, it restarts in setup mode and recreates its temporary network.

Reconnect to `edge-lit-clock-XXXX` and open `http://192.168.4.1/`. The page will identify the network it could not reach. Check the password or enter details for a different access point, then press **Save and Reboot** again.

Common causes include:

- an incorrect password;
- a misspelled SSID;
- weak Wi-Fi signal at the clock;
- a 5 GHz-only network;
- router access-control or client-isolation settings.

## Finding the clock's normal web page

After successful setup, the clock joins your normal Wi-Fi network. Its IP address is assigned by your router.

You can find the address by:

- checking the router's connected-device or DHCP-client list;
- viewing the serial startup output during installation;
- using a local network-discovery utility.

Open the address in a browser, for example:

```text
http://192.168.1.160/
```

The exact address will normally be different on your network.

## Brightness control

The clock combines two controls:

1. automatic or manually selected brightness from the web page;
2. the physical potentiometer, which acts as a maximum-brightness control.

This means the physical control can always reduce the display. Turning it fully down keeps the display off even when the web page is set to MAX.

### Automatic mode

In automatic mode, the clock uses its ambient-light sensor:

- darker room: lower display brightness;
- brighter room: higher display brightness.

Changes are smoothed to avoid visible flicker or sudden jumps.

### Manual mode

Use the web-page slider to choose a fixed brightness level. The **OFF** and **MAX** buttons quickly select 0% or 100%. The physical potentiometer still scales the result.

## Adjusting automatic brightness

The normal web page includes lower and upper lux settings.

- **Lower lux** is the light level at or below which automatic brightness reaches its minimum.
- **Upper lux** is the light level at or above which automatic brightness reaches its maximum.
- Values between the two thresholds are mapped smoothly between minimum and maximum.

A practical adjustment procedure:

1. Place the clock in the dimmest lighting in which it will normally be used.
2. Adjust the lower-lux value until the display is comfortably dim.
3. Place the clock in the brightest normal room lighting.
4. Adjust the upper-lux value until the display reaches the desired bright level.
5. Press **Save** to retain the settings after restart.

Changing sliders without pressing Save is temporary.

## Status indicator

Depending on the clock build, the status indicator may be a multicolour pixel or a simple LED.

The firmware distinguishes these operating states:

| State | Meaning |
|---|---|
| Not connected | The clock is not connected to Wi-Fi |
| Not synced | Wi-Fi is connected, but the time has not yet synchronised or the last sync is stale |
| Synced | Normal operation |
| Flashing red/fatal indication | Repeated internal task errors; restart the clock and report the fault if it recurs |

The exact colours depend on the fitted indicator hardware.

## Time synchronisation

The clock keeps time in UTC internally and applies the configured local offset and UK daylight-saving rules for display.

After power-on, allow a short time for Wi-Fi connection and NTP synchronisation. If an NTP server does not answer the first request, the clock automatically retries. Once valid time has been obtained, a temporary internet outage does not immediately stop the clock because the internal RTC continues running.

## Diagnostic TCP interface

The clock has a line-based diagnostic interface on TCP port `2323`. It is intended for maintenance and troubleshooting on a trusted local network. Commands must be followed by Enter so that a newline is sent.

Connect to the clock's normal IP address with a TCP terminal or netcat-style program, for example:

```text
nc 192.168.1.160 2323
```

Use the actual address assigned to your clock. Type `help` to see the available commands. The most useful diagnostic commands are:

| Command | Result |
|---|---|
| `status` | Current operating status from all modules |
| `error` | Current error counters and each module's latest error |
| `errors` | Up to 10 cached scheduler exception reports, including tracebacks |
| `errors clear` | Clear the cached scheduler exception reports |

The cached reports are stored only in RAM. They survive while the clock remains powered but are lost on restart. If a fault is intermittent, retrieve `errors` before power-cycling the clock. Clearing the cache does not clear the module error counters shown by `error`.

## Restarting the clock

For a normal restart, remove power briefly and reconnect it. A full power cycle also resets the Wi-Fi hardware cleanly.

The clock performs its own hard resets when entering Wi-Fi setup or after new credentials are saved; no manual intervention is normally needed.

## Troubleshooting

### The setup network appears, but the page does not open

- Confirm your device is still connected to `edge-lit-clock-XXXX`.
- Enter the full address `http://192.168.4.1/` rather than using a search box.
- Temporarily disable mobile data or any VPN that may route traffic away from the local network.
- Power-cycle the clock and try again.

### The setup network does not appear

- Wait at least several seconds after power-on.
- Check that the clock is receiving stable power.
- Move the phone or computer close to the clock.
- Power-cycle the clock.

### The clock repeatedly returns to setup mode

The saved network details are not working. Re-enter the SSID and password carefully. Confirm that the selected network provides 2.4 GHz service and has sufficient signal strength.

### The display is blank

- Turn the physical brightness potentiometer up.
- Open the normal web page and select **MAX**.
- Confirm the clock has power.
- If the status indicator is active but the digits remain blank, the display hardware may need service.

### Automatic brightness seems wrong

- Make sure the ambient-light sensor is not covered by the enclosure or an object.
- Adjust the lower and upper lux values from the normal web page.
- Press **Save** after calibration.
- Use the physical potentiometer to set the overall maximum brightness.

### The time is wrong

- Confirm the clock is connected to Wi-Fi and has internet access.
- Wait for NTP synchronisation after startup.
- If it remains incorrect, restart the clock.
- A consistent one-hour error may indicate that the configured timezone or daylight-saving region needs maintainer adjustment.

## Privacy and security notes

- The temporary setup AP is open, so perform setup in a trusted location.
- The Wi-Fi password is stored locally on the clock in `wifi.txt`.
- The normal web and diagnostic interfaces are intended for a trusted local network and do not provide internet-grade authentication or encryption.
- Do not expose the clock's web or TCP ports directly to the public internet.

## Saving brightness settings

The Save button stores all brightness controls in `brightness_config.txt`:

- Ambient sensor or Manual slider mode
- manual intensity
- lower lux threshold
- intensity at the lower threshold
- upper lux threshold
- intensity at and above the upper threshold

In automatic mode, light below the lower threshold turns the display off. At the lower threshold the configured lower intensity is used. Between the two lux thresholds the clock adjusts smoothly between the configured lower and upper intensities. At and above the upper threshold the configured upper intensity is used.

Changes take effect immediately, but are retained after a restart only after Save is pressed.
