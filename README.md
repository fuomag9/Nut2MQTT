# NUT to MQTT Bridge with Home Assistant Support

A lightweight Python bridge that connects to a NUT (Network UPS Tools) server and publishes UPS data to an MQTT broker. Features native Home Assistant integration via MQTT Discovery. No external binaries required - pure Python implementation.

## Features

- **Home Assistant MQTT Discovery** - Automatic sensor creation with proper units, device classes, and icons
- Pure Python NUT client implementation (no `upsc` or other binaries needed)
- Configurable via YAML file
- Supports authentication for both NUT and MQTT
- Two publish modes:
  - **Individual topics**: Each UPS variable published to separate MQTT topic
  - **JSON mode**: All variables published as single JSON payload
- Auto-discovery of UPS devices
- Device grouping in Home Assistant (all sensors grouped under one UPS device)
- Availability tracking (online/offline status)
- Configurable polling interval
- Automatic reconnection on connection loss
- Comprehensive logging

## Installation

1. Install Python dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Edit `config.yaml` to match your environment:

```yaml
nut:
  host: "10.10.102.2"           # Your NUT server IP
  port: 3493
  ups_name: "10.10.102.2"       # UPS name (leave empty for auto-detect)
  username: null                # Set if NUT requires authentication
  password: null

mqtt:
  host: "localhost"             # Your MQTT broker IP
  port: 1883
  username: null                # Set if MQTT requires authentication
  password: null
  topic_prefix: "nut"
  format: "individual"          # "individual" or "json"

homeassistant:
  discovery: true               # Enable Home Assistant MQTT Discovery
  discovery_prefix: "homeassistant"  # HA Discovery prefix

poll_interval: 30               # Poll every 30 seconds
log_level: "INFO"
```

## Usage

Run the bridge:

```bash
python nut2mqtt.py config.yaml
```

Or make it executable:

```bash
chmod +x nut2mqtt.py
./nut2mqtt.py config.yaml
```

## MQTT Topics

### Individual Mode (default)

Each UPS variable is published to a separate topic:

```
nut/10.10.102.2/battery.charge → "91"
nut/10.10.102.2/battery.voltage → "13.5"
nut/10.10.102.2/input.voltage → "225.7"
nut/10.10.102.2/ups.status → "OL CHRG"
...
```

### JSON Mode

All variables published to a single topic as JSON:

```
nut/10.10.102.2 → {"battery.charge": "91", "battery.voltage": "13.5", ...}
```

## Home Assistant Integration

### Automatic Discovery

When `homeassistant.discovery: true` is set in the config, the bridge will automatically:

1. Create a UPS device in Home Assistant with all metadata (manufacturer, model, serial number)
2. Add all available sensors as entities under this device
3. Configure proper units of measurement (%, V, W, Hz, A, etc.)
4. Assign appropriate device classes for correct visualization
5. Set custom icons for each sensor
6. Enable availability tracking (shows online/offline status)

### Sensors Created

Based on your UPS, sensors will include:

- **Battery Charge** (%) - with battery device class
- **Battery Voltage** (V) - with voltage device class
- **Battery Runtime** (s) - estimated runtime in seconds
- **Input Voltage** (V) - line voltage with measurement state class
- **Input Frequency** (Hz) - line frequency
- **Output Voltage** (V) - output voltage with measurement state class
- **Output Power** (W) - current power draw with measurement state class
- **Output Current** (A) - current in amperes
- **UPS Load** (%) - load percentage
- **UPS Status** - status string (OL=Online, CHRG=Charging, etc.)
- **UPS Model**, **Manufacturer**, **Serial Number**, etc.

All sensors are grouped under a single device in Home Assistant for easy organization.

### Example Home Assistant View

Once running, you'll see a device named after your UPS model (e.g., "TOWER_1000VA_230V") with all sensors organized underneath. The device card will show:

- Real-time battery status and charge level
- Input/output voltage and power
- Current load and estimated runtime
- All with appropriate icons and units

## Running as a Service

### systemd (Linux)

Create `/etc/systemd/system/nut2mqtt.service`:

```ini
[Unit]
Description=NUT to MQTT Bridge
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/Nut2MQTT
ExecStart=/usr/bin/python3 /path/to/Nut2MQTT/nut2mqtt.py /path/to/Nut2MQTT/config.yaml
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl enable nut2mqtt
sudo systemctl start nut2mqtt
sudo systemctl status nut2mqtt
```

### Docker Compose (Recommended)

1. Make sure your `config.yaml` is in the project directory

2. Start the container:

```bash
docker-compose up -d
```

3. View logs:

```bash
docker-compose logs -f
```

4. Stop the container:

```bash
docker-compose down
```

The docker-compose.yaml uses host networking for easy access to your NUT server and MQTT broker. Adjust the timezone in the environment section if needed.

### Docker (Manual)

Build the image:

```bash
docker build -t nut2mqtt .
```

Run the container:

```bash
docker run -d \
  --name nut2mqtt \
  --restart unless-stopped \
  --network host \
  -v $(pwd)/config.yaml:/config/config.yaml:ro \
  -e TZ=Europe/Rome \
  nut2mqtt
```

View logs:

```bash
docker logs -f nut2mqtt
```

## Troubleshooting

### Enable debug logging

Set `log_level: "DEBUG"` in `config.yaml` to see detailed connection and data information.

### Connection issues

- Verify NUT server is accessible: `telnet 10.10.102.2 3493`
- Check firewall rules allow connections to NUT (port 3493) and MQTT (port 1883)
- Verify UPS name is correct (check NUT server configuration)

### Authentication errors

If your NUT server requires authentication, set `username` and `password` in the `nut` section of `config.yaml`.

### Home Assistant not discovering sensors

1. Ensure MQTT integration is configured in Home Assistant
2. Check `homeassistant.discovery: true` in `config.yaml`
3. Verify the discovery prefix matches your Home Assistant MQTT config (default: `homeassistant`)
4. Check MQTT broker logs to confirm discovery messages are being received
5. Restart the bridge to re-send discovery messages
6. Check Home Assistant logs for any MQTT-related errors

## License

MIT License - feel free to use and modify as needed.
