# Nefit Easy Local

A Home Assistant custom integration that controls a Nefit Easy thermostat on the local network.
The integration does not use the Bosch cloud.

## How it works

The thermostat has no open ports. It opens one XMPP session to `wa2-mz36-qrmzh6.bosch.de` on TCP port 5222.
The session has no TLS, and the thermostat does not verify the server.

This integration contains a small XMPP server. A local DNS record sends the thermostat to Home Assistant.
The integration then sends requests to the thermostat and reads the encrypted answers.

## Requirements

- Home Assistant with host networking (Home Assistant OS, Supervised, or a container with `--network host`).
- TCP port 5222 on the Home Assistant host must be free.
- A DNS server on your network where you can add a record for one host name.
- The serial number and the access code from the back of the thermostat, and your Nefit Easy app password.

Tested with Home Assistant 2026.12.1 and thermostat firmware 02.22.00.

## Installation

1. Copy the directory `custom_components/nefit_easy_local` to the `custom_components` directory of Home Assistant.
   As an alternative, add this repository to HACS as a custom repository of the type Integration.
2. Restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration** and select **Nefit Easy Local**.
4. Enter the serial number, the access code, the password and the port.
5. Remove or disable other integrations that connect to the same thermostat through Bosch.
   They cannot connect after the next step.
6. Add a DNS record on your local DNS server: `wa2-mz36-qrmzh6.bosch.de` -> the IP address of Home Assistant.
7. Restart the thermostat, or wait until it connects again.

The entities become available when the thermostat connects.

## Entities

- Climate: room temperature, target temperature, presets `Manual` and `Clock`, heating state.
- Sensors: room temperature, target temperature, supply temperature, outdoor temperature, system pressure, boiler state.

## Limits

- The Nefit Easy app does not work while the DNS record is active.
- The thermostat gets its time, the outdoor temperature and alarm data from Bosch services.
  This integration cannot answer those requests, because their encryption key is not known.
  The thermostat keeps its clock when it connects again, but not after a power cycle.
  After a power cycle the clock shows the year 2000, and a clock program uses the wrong time.
  To set the clock, remove the DNS record, restart the thermostat, and add the record again.
- The outdoor temperature sensor has no value when the thermostat has no weather data.
- The preset change (`Manual`/`Clock`) is not tested on a real thermostat.

## Security

- The integration accepts a session only from a thermostat with a configured serial number.
  It cannot verify the thermostat, because the password of the thermostat is not known.
- Message bodies are encrypted with a key from the access code and the password.
  A device without these two values cannot read data or change settings.
- Make sure that port 5222 is reachable only from your local network.

## Development

Run the tests with `python3 -m unittest discover -s tests`.
The tests use a simulated thermostat and do not need Home Assistant.
