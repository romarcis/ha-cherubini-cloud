"""Constants for the Cherubini Cloud integration."""

from __future__ import annotations

DOMAIN = "cherubini_cloud"

BASE_URL = "https://chcloud.it"
APP_ID = "metaCherubini"

CONF_DEVICES = "devices"
CONF_UID = "uid"
CONF_PID = "pid"
CONF_VID = "vid"
CONF_KIND = "kind"

KIND_AWNING = "awning"
KIND_SHUTTER = "shutter"
KINDS = [KIND_AWNING, KIND_SHUTTER]

# Cherubini Wi-Fi motor product ids (from the BT Remote / Meta app)
WIFI_PIDS = {
    "1": "Ora Wi-Fi",
    "2": "Open Wi-Fi",
    "10": "Insta Wi-Fi",
    "15": "Dimio Wi-Fi",
    "17": "Ora Senso Wi-Fi",
    "18": "Senso Wi-Fi",
}
DEFAULT_PID = "1"
DEFAULT_VID = "1"

# zrxSerial device commands
CMD_GO_TO_LEVEL = 101
CMD_STOP = 102
CMD_GET_LEVEL = 106

# Window covering parameter used by the motor; motor level runs 0..99.
# The app's "full open" is level 99 (shutter rolled up). On an awning that
# means retracted, so awnings use the inverted scale in Home Assistant.
LEVEL_PARAM = 13
LEVEL_MAX = 99

SCAN_INTERVAL_SECONDS = 120
FAST_SCAN_INTERVAL_SECONDS = 5
FAST_SCAN_MAX_SECONDS = 150
