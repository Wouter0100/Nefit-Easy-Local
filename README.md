# Nefit Easy Local

A Home Assistant integration that controls a Nefit Easy thermostat on your local network, without the Bosch cloud.

The thermostat connects to Home Assistant instead of to the Bosch servers.
Home Assistant reads the status and changes the settings directly.
Your heating control then continues to work when the internet connection or the Bosch service is down.

> [!NOTE]
> This project is not affiliated with Nefit or Bosch.
> It was tested with one Nefit Easy with firmware 02.22.00.
> Other Bosch thermostats that use the same protocol (Worcester Wave, Junkers Control CT100, Buderus Logamatic TC100) possibly work, but they were not tested.

## Features

- **Climate:** room temperature, target temperature, heating state, and the presets `manual` and `clock`.
- **Sensors:** room, target, supply and outdoor temperature, system pressure, burner power, energy use this year (kWh) and gas use this year (m³), boiler state.
  Display code, cause code and hot water operation are available as disabled diagnostic sensors.
- **Switches:** hot water, holiday mode, fireplace mode, shower timer, today as Sunday, tomorrow as Sunday, preheating, weather-dependent control, lock of the thermostat buttons.
- **Select:** active clock program.
- **Numbers:** shower timer duration, temperature adjustment.
- **Problem sensors:** maintenance required, refill needed, system leak, ignition, gas valve.
- **Clock:** Home Assistant keeps the clock of the thermostat correct.
- Setup in the user interface. English and Dutch translations. Diagnostics download with the credentials removed.

## How it works

The thermostat has no local API and no open ports.
It opens one XMPP session to `wa2-mz36-qrmzh6.bosch.de` on TCP port 5222.
This session has no TLS, and the thermostat does not verify the server.

This integration contains a small XMPP server.
A DNS record on your network sends the thermostat to Home Assistant.
The integration then sends requests to the thermostat and decrypts the answers with your access code and password.

```
Thermostat --XMPP, port 5222--> Home Assistant (this integration)
     ^                                   |
     +---- DNS: wa2-mz36-qrmzh6.bosch.de = IP address of Home Assistant
```

## Requirements

- A recent Home Assistant release. The integration was tested with 2026.12. Older releases were not tested.
- Home Assistant must be reachable on TCP port 5222.
  Home Assistant OS and Supervised use host networking, so no action is necessary.
  For a container installation, use `--network host` or publish port 5222.
- A DNS server on your network where you can add a record for one host name.
  Examples are AdGuard Home, Pi-hole, and most routers.
- The serial number and the access code of the thermostat.
  They are on the back of the thermostat and in the manual.
- The password that you chose in the Nefit Easy app.

## Installation

### HACS

1. Open HACS and select **Custom repositories** in the menu.
2. Add `https://github.com/Wouter0100/Nefit-Easy-Local` with the type **Integration**.
3. Install **Nefit Easy Local**.
4. Restart Home Assistant.

### Manual

1. Copy the directory `custom_components/nefit_easy_local` to the `custom_components` directory of your Home Assistant configuration.
2. Restart Home Assistant.

## Configuration

1. Go to **Settings > Devices & services > Add integration** and select **Nefit Easy Local**.
2. Enter the serial number, the access code and the password. Keep port 5222.
3. Disable other integrations that connect to the same thermostat through Bosch.
   They cannot connect after the next step.
4. Add a DNS record on your local DNS server.
   The name is `wa2-mz36-qrmzh6.bosch.de`. The value is the IP address of Home Assistant.
5. Wait some minutes, or remove the thermostat from its wall plate for a moment to restart it.

The entities become available when the thermostat connects.
After a network change, the thermostat can need up to 5 minutes before it connects.

To go back to the Bosch cloud, remove the DNS record and restart the thermostat.

### Options

| Option | Default | Description |
| --- | --- | --- |
| Keep the thermostat clock correct | On | Sets the clock when it differs more than 90 seconds from Home Assistant. |

## Limits

- **The Nefit Easy app does not work** while the DNS record is active. The app needs the Bosch cloud.
- **The outdoor temperature is not updated.**
  The thermostat gets it from a Bosch weather service, and the encryption key of that service is not known.
  The resource is read-only, so Home Assistant cannot supply a value.
  The sensor shows the last value that the thermostat received.
  This has an effect on the heating only if you use weather-dependent control.
- **Firmware updates** do not arrive while the thermostat is local.
- The thermostat does not use TLS. This is a property of the device and cannot be changed.
- Not all switches and numbers were tested on a real thermostat. Their resources come from other open-source clients.
- The presence detection profiles (home entrance detection) are not available.

## Security

- The integration accepts a session only for a serial number that you configured.
  It cannot verify the identity of the thermostat, because the password of the thermostat itself is not known.
- Requests and answers are encrypted with a key that is derived from the access code and the password.
  A device without these values cannot read your data or change your settings.
- Do not make port 5222 reachable from the internet.

## Troubleshooting

- **The entities stay unavailable.**
  Make sure that the DNS record is active for the thermostat.
  The thermostat must use the DNS server that has the record.
  Then restart the thermostat.
- **"Cannot listen on TCP port 5222".**
  A different program uses the port. Stop that program, or forward a different port to 5222.
- **"Cannot decrypt the response".**
  The access code or the password is incorrect. Remove the integration and add it again.

For more data, enable debug logging:

```yaml
logger:
  logs:
    custom_components.nefit_easy_local: debug
```

## Development

The protocol core (`xmpp.py` and `api.py`) has no Home Assistant imports.
The tests use a simulated thermostat:

```
pip install cryptography
python3 -m unittest discover -s tests
```

Protocol notes that are not in other open-source clients:

- A `PUT` request must have raw CR LF line ends.
  The Bosch server converts the `&#13;` form that clients send. The thermostat rejects that form with status 400.
- The thermostat is ready for requests only after it sends its presence stanza.
  An earlier request makes it stall and connect again.
- `/gateway/time/current` accepts a write only in the form `YYYY-MM-DDTHH:MM:SS`.

## Credits

The message format and the key derivation come from the work of others:
[bosch-xmpp](https://github.com/robertklep/bosch-xmpp) by Robert Klep,
[ha-nefiteasy](https://github.com/ksya/ha-nefiteasy) and
[nefit_easy_protocol](https://github.com/marcelrv/nefit_easy_protocol).

## Licence

MIT. See [LICENSE](LICENSE).
