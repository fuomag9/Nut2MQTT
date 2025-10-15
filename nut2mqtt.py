#!/usr/bin/env python3
"""
NUT to MQTT Bridge with Home Assistant Discovery
Connects to NUT (Network UPS Tools) server and publishes UPS data to MQTT broker
Supports Home Assistant MQTT Discovery for automatic entity creation
"""

import socket
import time
import json
import logging
import sys
import re
from typing import Dict, Optional, List, Tuple
import paho.mqtt.client as mqtt
import yaml


class NUTClient:
    """Pure Python NUT client implementation without external binaries"""

    def __init__(self, host: str, port: int = 3493, username: Optional[str] = None,
                 password: Optional[str] = None, timeout: int = 5):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.timeout = timeout
        self.socket = None

    def connect(self):
        """Establish connection to NUT server"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(self.timeout)
            self.socket.connect((self.host, self.port))
            logging.info(f"Connected to NUT server at {self.host}:{self.port}")

            # Authenticate if credentials provided
            if self.username and self.password:
                self._authenticate()

        except Exception as e:
            logging.error(f"Failed to connect to NUT server: {e}")
            raise

    def _authenticate(self):
        """Authenticate with NUT server"""
        try:
            self._send_command(f"USERNAME {self.username}")
            self._send_command(f"PASSWORD {self.password}")
            logging.info("Authentication successful")
        except Exception as e:
            logging.error(f"Authentication failed: {e}")
            raise

    def _send_command(self, command: str) -> str:
        """Send command to NUT server and receive response"""
        if not self.socket:
            raise ConnectionError("Not connected to NUT server")

        try:
            self.socket.sendall(f"{command}\n".encode('utf-8'))
            response = b""

            while True:
                chunk = self.socket.recv(4096)
                if not chunk:
                    break
                response += chunk
                if b"\n" in response:
                    break

            return response.decode('utf-8').strip()

        except socket.timeout:
            logging.warning(f"Timeout waiting for response to: {command}")
            return ""
        except Exception as e:
            logging.error(f"Error sending command '{command}': {e}")
            raise

    def list_ups(self) -> List[str]:
        """List all UPS devices on the server"""
        response = self._send_command("LIST UPS")
        ups_list = []

        for line in response.split('\n'):
            if line.startswith('UPS '):
                parts = line.split(' ', 2)
                if len(parts) >= 2:
                    ups_list.append(parts[1])

        return ups_list

    def get_ups_vars(self, ups_name: str) -> Dict[str, str]:
        """Get all variables for a specific UPS"""
        response = self._send_command(f"LIST VAR {ups_name}")
        vars_dict = {}

        for line in response.split('\n'):
            if line.startswith('VAR '):
                parts = line.split(' ', 3)
                if len(parts) >= 4:
                    var_name = parts[2].strip('"')  # Strip quotes from variable name
                    var_value = parts[3].strip('"')  # Strip quotes from value
                    vars_dict[var_name] = var_value

        return vars_dict

    def disconnect(self):
        """Close connection to NUT server"""
        if self.socket:
            try:
                self._send_command("LOGOUT")
            except:
                pass
            self.socket.close()
            self.socket = None
            logging.info("Disconnected from NUT server")


class NUT2MQTT:
    """Bridge between NUT server and MQTT broker with Home Assistant Discovery"""

    # Home Assistant sensor metadata
    SENSOR_CONFIGS = {
        'battery.charge': {'name': 'Battery Charge', 'unit': '%', 'device_class': 'battery', 'icon': 'mdi:battery'},
        'battery.voltage': {'name': 'Battery Voltage', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:flash'},
        'battery.runtime': {'name': 'Battery Runtime', 'unit': 's', 'device_class': 'duration', 'icon': 'mdi:timer-outline'},
        'battery.low': {'name': 'Battery Low Threshold', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:battery-alert'},
        'input.voltage': {'name': 'Input Voltage', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:transmission-tower'},
        'input.frequency': {'name': 'Input Frequency', 'unit': 'Hz', 'device_class': 'frequency', 'icon': 'mdi:sine-wave'},
        'input.voltage.nominal': {'name': 'Input Voltage Nominal', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:transmission-tower'},
        'input.transfer.high': {'name': 'Input Transfer High', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:arrow-up-bold'},
        'input.transfer.low': {'name': 'Input Transfer Low', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:arrow-down-bold'},
        'output.voltage': {'name': 'Output Voltage', 'unit': 'V', 'device_class': 'voltage', 'icon': 'mdi:power-plug'},
        'output.current': {'name': 'Output Current', 'unit': 'A', 'device_class': 'current', 'icon': 'mdi:current-ac'},
        'output.power': {'name': 'Output Power', 'unit': 'W', 'device_class': 'power', 'icon': 'mdi:lightning-bolt'},
        'output.power.nominal': {'name': 'Output Power Nominal', 'unit': 'W', 'device_class': 'power', 'icon': 'mdi:lightning-bolt-outline'},
        'output.frequency': {'name': 'Output Frequency', 'unit': 'Hz', 'device_class': 'frequency', 'icon': 'mdi:sine-wave'},
        'ups.load': {'name': 'UPS Load', 'unit': '%', 'device_class': None, 'icon': 'mdi:gauge'},
        'ups.status': {'name': 'UPS Status', 'unit': None, 'device_class': None, 'icon': 'mdi:information-outline'},
        'ups.model': {'name': 'UPS Model', 'unit': None, 'device_class': None, 'icon': 'mdi:information'},
        'ups.serial': {'name': 'UPS Serial', 'unit': None, 'device_class': None, 'icon': 'mdi:barcode'},
        'ups.mfr': {'name': 'UPS Manufacturer', 'unit': None, 'device_class': None, 'icon': 'mdi:factory'},
        'ups.id': {'name': 'UPS ID', 'unit': None, 'device_class': None, 'icon': 'mdi:identifier'},
        'ups.type': {'name': 'UPS Type', 'unit': None, 'device_class': None, 'icon': 'mdi:information'},
        'ups.test.result': {'name': 'UPS Test Result', 'unit': None, 'device_class': None, 'icon': 'mdi:test-tube'},
        'ups.test.date': {'name': 'UPS Test Date', 'unit': None, 'device_class': None, 'icon': 'mdi:calendar'},
        'ups.temperature': {'name': 'UPS Temperature', 'unit': '°C', 'device_class': 'temperature', 'icon': 'mdi:thermometer'},
    }

    def __init__(self, config: Dict):
        self.config = config
        self.nut_client = None
        self.mqtt_client = None
        self.running = False
        self.discovery_sent = False

        # Setup logging
        log_level = getattr(logging, config.get('log_level', 'INFO').upper())
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )

    def setup_nut(self):
        """Initialize NUT client"""
        nut_config = self.config['nut']
        self.nut_client = NUTClient(
            host=nut_config['host'],
            port=nut_config.get('port', 3493),
            username=nut_config.get('username'),
            password=nut_config.get('password'),
            timeout=nut_config.get('timeout', 5)
        )
        self.nut_client.connect()

    def setup_mqtt(self):
        """Initialize MQTT client"""
        mqtt_config = self.config['mqtt']

        self.mqtt_client = mqtt.Client(
            client_id=mqtt_config.get('client_id', 'nut2mqtt'),
            clean_session=mqtt_config.get('clean_session', True)
        )

        # Set username/password if provided
        if mqtt_config.get('username') and mqtt_config.get('password'):
            self.mqtt_client.username_pw_set(
                mqtt_config['username'],
                mqtt_config['password']
            )

        # Setup callbacks
        self.mqtt_client.on_connect = self._on_mqtt_connect
        self.mqtt_client.on_disconnect = self._on_mqtt_disconnect

        # Connect to broker
        self.mqtt_client.connect(
            mqtt_config['host'],
            mqtt_config.get('port', 1883),
            mqtt_config.get('keepalive', 60)
        )
        self.mqtt_client.loop_start()

    def _on_mqtt_connect(self, client, userdata, flags, rc):
        """MQTT connection callback"""
        if rc == 0:
            logging.info("Connected to MQTT broker")
        else:
            logging.error(f"Failed to connect to MQTT broker, return code: {rc}")

    def _on_mqtt_disconnect(self, client, userdata, rc):
        """MQTT disconnection callback"""
        if rc != 0:
            logging.warning(f"Unexpected MQTT disconnection, return code: {rc}")
        else:
            logging.info("Disconnected from MQTT broker")

    def _sanitize_name(self, name: str) -> str:
        """Sanitize name for Home Assistant entity IDs"""
        return re.sub(r'[^a-z0-9_]', '_', name.lower())

    def _get_device_info(self, ups_name: str, ups_data: Dict[str, str]) -> Dict:
        """Generate Home Assistant device information"""
        device_id = self._sanitize_name(ups_name)

        device_info = {
            "identifiers": [f"nut_{device_id}"],
            "name": ups_data.get('ups.model', ups_name),
            "manufacturer": ups_data.get('ups.mfr', 'Unknown'),
            "model": ups_data.get('ups.model', 'UPS'),
            "sw_version": ups_data.get('driver.version', 'N/A'),
            "via_device": "NUT2MQTT Bridge"
        }

        if 'ups.serial' in ups_data:
            device_info["serial_number"] = ups_data['ups.serial']

        return device_info

    def _publish_ha_discovery(self, ups_name: str, ups_data: Dict[str, str]):
        """Publish Home Assistant MQTT Discovery messages"""
        if not self.config.get('homeassistant', {}).get('discovery', False):
            return

        ha_config = self.config.get('homeassistant', {})
        discovery_prefix = ha_config.get('discovery_prefix', 'homeassistant')
        mqtt_config = self.config['mqtt']
        base_topic = mqtt_config.get('topic_prefix', 'nut')

        device_info = self._get_device_info(ups_name, ups_data)
        device_id = self._sanitize_name(ups_name)

        logging.info(f"Publishing Home Assistant discovery for {len(ups_data)} sensors")

        for var_name, var_value in ups_data.items():
            # Get sensor configuration or create default
            sensor_config = self.SENSOR_CONFIGS.get(var_name, {
                'name': var_name.replace('.', ' ').title(),
                'unit': None,
                'device_class': None,
                'icon': 'mdi:gauge'
            })

            # Create unique ID and object ID
            object_id = self._sanitize_name(f"{ups_name}_{var_name}")
            unique_id = f"nut_{device_id}_{self._sanitize_name(var_name)}"

            # State topic
            state_topic = f"{base_topic}/{ups_name}/{var_name}"

            # Discovery topic
            discovery_topic = f"{discovery_prefix}/sensor/{device_id}/{self._sanitize_name(var_name)}/config"

            # Build discovery payload
            discovery_payload = {
                "unique_id": unique_id,
                "state_topic": state_topic,
                "name": sensor_config['name'],
                "device": device_info,
                "availability_topic": f"{base_topic}/{ups_name}/availability",
                "payload_available": "online",
                "payload_not_available": "offline"
            }

            # Add optional fields
            if sensor_config.get('unit'):
                discovery_payload["unit_of_measurement"] = sensor_config['unit']
            if sensor_config.get('device_class'):
                discovery_payload["device_class"] = sensor_config['device_class']
            if sensor_config.get('icon'):
                discovery_payload["icon"] = sensor_config['icon']

            # Add state_class for long-term statistics in Home Assistant
            # All numeric sensors with units should have state_class = "measurement"
            numeric_sensors = [
                'battery.charge', 'battery.voltage', 'battery.runtime', 'battery.low',
                'input.voltage', 'input.frequency', 'input.voltage.nominal',
                'input.transfer.high', 'input.transfer.low',
                'output.voltage', 'output.current', 'output.power', 'output.power.nominal',
                'output.frequency', 'ups.load', 'ups.temperature'
            ]

            if var_name in numeric_sensors:
                discovery_payload["state_class"] = "measurement"

            # Total/cumulative sensors use "total_increasing" for energy/counters
            elif var_name in ['ups.realpower.nominal']:
                discovery_payload["state_class"] = "total_increasing"

            # Publish discovery message
            payload_json = json.dumps(discovery_payload)
            self.mqtt_client.publish(
                discovery_topic,
                payload_json,
                qos=1,
                retain=True
            )
            logging.debug(f"Published HA discovery for {var_name} to {discovery_topic}")
            logging.debug(f"Payload: {payload_json}")

        # Publish availability as online
        availability_topic = f"{base_topic}/{ups_name}/availability"
        self.mqtt_client.publish(availability_topic, "online", qos=1, retain=True)

        logging.info("Home Assistant discovery messages published successfully")
        self.discovery_sent = True

    def publish_ups_data(self, ups_name: str, data: Dict[str, str]):
        """Publish UPS data to MQTT"""
        mqtt_config = self.config['mqtt']
        base_topic = mqtt_config.get('topic_prefix', 'nut')

        # Publish format based on config
        publish_format = mqtt_config.get('format', 'individual')

        if publish_format == 'json':
            # Publish all data as single JSON message
            topic = f"{base_topic}/{ups_name}"
            payload = json.dumps(data)
            self.mqtt_client.publish(topic, payload,
                                    qos=mqtt_config.get('qos', 0),
                                    retain=mqtt_config.get('retain', False))
            logging.debug(f"Published to {topic}: {payload}")

        else:  # individual topics
            # Publish each variable to separate topic
            for var_name, var_value in data.items():
                topic = f"{base_topic}/{ups_name}/{var_name}"
                self.mqtt_client.publish(topic, var_value,
                                        qos=mqtt_config.get('qos', 0),
                                        retain=mqtt_config.get('retain', False))
                logging.debug(f"Published to {topic}: {var_value}")

    def run(self):
        """Main loop"""
        self.running = True

        try:
            self.setup_nut()
            self.setup_mqtt()

            # Get UPS name from config or discover
            ups_name = self.config['nut'].get('ups_name')
            if not ups_name:
                ups_list = self.nut_client.list_ups()
                if not ups_list:
                    raise RuntimeError("No UPS devices found on NUT server")
                ups_name = ups_list[0]
                logging.info(f"Auto-detected UPS: {ups_name}")

            poll_interval = self.config.get('poll_interval', 30)
            logging.info(f"Starting polling loop (interval: {poll_interval}s)")

            while self.running:
                try:
                    # Get UPS data
                    ups_data = self.nut_client.get_ups_vars(ups_name)

                    if ups_data:
                        logging.info(f"Retrieved {len(ups_data)} variables from UPS '{ups_name}'")

                        # Send Home Assistant discovery on first successful poll
                        if not self.discovery_sent:
                            self._publish_ha_discovery(ups_name, ups_data)

                        self.publish_ups_data(ups_name, ups_data)
                    else:
                        logging.warning(f"No data retrieved from UPS '{ups_name}'")

                except Exception as e:
                    logging.error(f"Error in polling loop: {e}")
                    # Try to reconnect
                    try:
                        self.nut_client.disconnect()
                        time.sleep(5)
                        self.nut_client.connect()
                    except Exception as reconnect_error:
                        logging.error(f"Reconnection failed: {reconnect_error}")

                # Wait for next poll
                time.sleep(poll_interval)

        except KeyboardInterrupt:
            logging.info("Received shutdown signal")
        except Exception as e:
            logging.error(f"Fatal error: {e}")
            raise
        finally:
            self.shutdown()

    def shutdown(self):
        """Clean shutdown"""
        self.running = False

        # Mark device as unavailable in Home Assistant
        if self.mqtt_client and self.config.get('homeassistant', {}).get('discovery', False):
            mqtt_config = self.config['mqtt']
            base_topic = mqtt_config.get('topic_prefix', 'nut')
            ups_name = self.config['nut'].get('ups_name', '')
            if ups_name:
                availability_topic = f"{base_topic}/{ups_name}/availability"
                self.mqtt_client.publish(availability_topic, "offline", qos=1, retain=True)
                logging.info("Marked device as offline in Home Assistant")

        if self.nut_client:
            self.nut_client.disconnect()

        if self.mqtt_client:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()

        logging.info("Shutdown complete")


def load_config(config_file: str) -> Dict:
    """Load configuration from YAML file"""
    with open(config_file, 'r') as f:
        return yaml.safe_load(f)


def main():
    if len(sys.argv) < 2:
        print("Usage: python nut2mqtt.py <config_file>")
        print("Example: python nut2mqtt.py config.yaml")
        sys.exit(1)

    config_file = sys.argv[1]

    try:
        config = load_config(config_file)
        bridge = NUT2MQTT(config)
        bridge.run()
    except Exception as e:
        logging.error(f"Failed to start: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
