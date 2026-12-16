import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)

FORECAST = {
    "current": {"temperature_2m": 21.6, "weather_code": 61, "cloud_cover": 80, "rain": 1.2, "showers": 0.3,
                "snowfall": 0, "wind_speed_10m": 9.5, "is_day": 1},
    "daily": {"sunrise": [1700000000], "sunset": [1700040000]},
}


def load(data_home):
    old = os.environ.get("XDG_DATA_HOME")
    os.environ["XDG_DATA_HOME"] = data_home
    try:
        loader = importlib.machinery.SourceFileLoader("hivemux_office_weather", os.path.join(BIN, "hivemux-office"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod
    finally:
        if old is None:
            os.environ.pop("XDG_DATA_HOME", None)
        else:
            os.environ["XDG_DATA_HOME"] = old


class OfficeWeatherTest(unittest.TestCase):
    def test_chosen_place_gives_the_page_the_weather_outside(self):
        with tempfile.TemporaryDirectory() as tmp:
            office = load(tmp)
            asked = []

            def get_json(url, timeout=8):
                asked.append(url)
                return FORECAST

            w = office.Weather()
            with mock.patch.object(office, "get_json", side_effect=get_json), \
                 mock.patch.object(office, "geocode", return_value=("Seoul", 37.566, 126.978)):
                office.set_place("Seoul")                 # the user picks a place in the building's settings
                self.assertIsNone(w.state())              # not known yet: the page keeps what it has
                w.update()                                # the server asks for the weather
                state = w.state()                         # what /state hands to the page
            self.assertEqual(state["place"], "Seoul")
            self.assertEqual(state["temp"], 21.6)
            self.assertEqual(state["code"], 61)
            self.assertAlmostEqual(state["rain"], 1.5)
            self.assertEqual(state["sunrise"], 1700000000)
            self.assertEqual(state["sunset"], 1700040000)
            self.assertIn("latitude=37.566", asked[0])
            self.assertTrue(os.path.exists(office.WEATHER_FILE))   # kept for a new server

            office.set_place("off")                       # turned off: no weather, the sun still follows the time
            self.assertEqual(w.state(), {"off": True})


if __name__ == "__main__":
    unittest.main()
