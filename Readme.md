# SmartView 3 to MQTT

Reads live electricity and gas data from a SmartView 3 in-home display, supplied with some UK smart meters, and sends it to Home Assistant over MQTT. The sensors appear in Home Assistant by themselves, as one device called "Smart meter".

This is a fork of [Tyler-Ward/smart_meter_prometheus_exporter](https://github.com/Tyler-Ward/smart_meter_prometheus_exporter), which worked out the display's data format ([blog post](https://www.scorpia.co.uk/2025/04/21/extracting-power-data-from-a-smart-meter-display/)). It replaces the Prometheus output with MQTT and works with any electricity meter ID.

## Sensors

- **Electricity:** power, meter reading, and usage and cost for today, this week and this month. The export meter is included but disabled by default.
- **Gas:** meter reading, and usage and cost for today, this week and this month
- **Previous day, week and month:** added if the display sends them

A sensor appears when its first reading arrives, which can take a few minutes. Sensors become unavailable if readings stop, or if the program or its connection to the broker goes down.

For the Energy dashboard, use "Electricity meter" and "Gas meter".

## Wiring

The display's micro USB port isn't a real USB connection. It sends serial data (115200 baud) on the D- wire, so it needs a USB-serial adapter in between.

| Display (USB) | FTDI cable (TTL-234X-5V) | Arduino Nano used as an adapter |
| --- | --- | --- |
| VCC | 5V | 5V |
| D- | RX | TX1 |
| D+ | not connected | not connected |
| GND | GND | GND |

On a Nano, also connect RST to GND. That keeps its processor switched off, so only its USB-serial chip is used and it needs no program.

The display needs a micro USB data cable with a slim plug. Don't connect the display's own charger as well.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `MQTT_HOST` | required | Address of the MQTT broker |
| `MQTT_PORT` | `1883` | |
| `MQTT_USER` | empty | |
| `MQTT_PASSWORD` | empty | Never put this in the repository |
| `STALE_AFTER` | `300` | Seconds without readings before the sensors become unavailable |
| `MQTT_PREFIX` | `smartview3` | Start of the MQTT topics and sensor IDs |
| `MQTT_DISCOVERY_PREFIX` | `homeassistant` | Home Assistant's discovery prefix |
| `SERIAL_PORT` | `/dev/ttyUSB0` | Serial port inside the container |
| `RECORD_DATA` | `false` | Saves the raw data to `/packet_logs` for troubleshooting |

## Docker

Find the adapter's name with `ls /dev/serial/by-id/`, then:

``` yml
services:
  smartview3-mqtt:
    image: ghcr.io/YOUR-GITHUB-NAME/YOUR-REPOSITORY:master
    restart: unless-stopped
    devices:
      - "/dev/serial/by-id/YOUR-ADAPTER:/dev/ttyUSB0"
    environment:
      MQTT_HOST: 192.168.1.11
      MQTT_USER: smartmeter
      MQTT_PASSWORD: ${MQTT_PASSWORD}
```

Keep the password in a `.env` file next to the compose file, which git ignores.

### Unraid

In Docker > Add Container, set the repository to the image above and add `--restart unless-stopped` to the extra parameters. Then add:

- a **Device**: `/dev/serial/by-id/YOUR-ADAPTER:/dev/ttyUSB0`
- a **Variable** for each of `MQTT_HOST`, `MQTT_USER` and `MQTT_PASSWORD`

If the adapter is unplugged, the program keeps trying to reconnect. If it doesn't recover, restart the container.

## Tests

``` sh
pip install -r requirements.txt
python -m unittest discover -s tests
```
