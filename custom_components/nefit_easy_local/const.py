"""Constants for the Nefit Easy Local integration."""

DOMAIN = "nefit_easy_local"

CONF_SERIAL = "serial"
CONF_ACCESS_KEY = "access_key"

DEFAULT_PORT = 5222

URI_STATUS = "/ecus/rrc/uiStatus"
URI_FIRMWARE = "/gateway/versionFirmware"
URI_SUPPLY_TEMPERATURE = "/heatingCircuits/hc1/actualSupplyTemperature"
URI_PRESSURE = "/system/appliance/systemPressure"
URI_OUTDOOR_TEMPERATURE = "/system/sensors/temperatures/outdoor_t1"
URI_MANUAL_SETPOINT = "/heatingCircuits/hc1/temperatureRoomManual"
URI_OVERRIDE_STATUS = "/heatingCircuits/hc1/manualTempOverride/status"
URI_OVERRIDE_TEMPERATURE = "/heatingCircuits/hc1/manualTempOverride/temperature"
URI_USER_MODE = "/heatingCircuits/hc1/usermode"
