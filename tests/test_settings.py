"""Keep the public settings template, implementation and guide in sync."""
from pathlib import Path
import re
import sys
import tomllib

sys.path.insert(0, ".")
from weather_extra import DEFAULT_GROUPS, PAGE_IDS, parse_groups

settings = tomllib.loads(Path("settings.example.toml").read_text())
assert settings["CIRCUITPY_WIFI_SSID"] == "YOUR_WIFI"
assert settings["CIRCUITPY_WIFI_PASSWORD"] == "YOUR_PASSWORD"
groups = parse_groups(settings.get)
names = tuple(tuple(PAGE_IDS[index] for index in group) for group in groups)
assert names == DEFAULT_GROUPS

keys = set(re.findall(r'"((?:CIRCUITPY|WEEWX)_[A-Z_]+)"', Path("code.py").read_text()))
keys.update("WEEWX_BUTTON_" + button + "_SCREENS" for button in "ABCD")
assert keys == set(settings), keys.symmetric_difference(settings)
guide = Path("docs/settings.md").read_text()
assert all(key in guide for key in keys)
print("Settings template, documentation and screen groups agree.")
