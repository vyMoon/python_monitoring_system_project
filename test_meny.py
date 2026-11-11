import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from menu import Menu
from menu import format_alarms


class MenuTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.alarm_path = Path(self.temp_dir.name) / "alarms.txt"
        with patch.object(sys, "argv", ["index.py"]):
            self.menu = Menu()
        self.menu._alarm_file_path = lambda: self.alarm_path

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_format_alarms_returns_text_without_changing_input(self):
        alarm_values = (("cpu", 80), ("disk", 40))

        first_result = format_alarms(alarm_values)
        second_result = format_alarms(alarm_values)

        self.assertEqual(
            first_result,
            "1. Alarm - type: cpu, target: 80\n"
            "2. Alarm - type: disk, target: 40",
        )
        self.assertEqual(second_result, first_result)
        self.assertEqual(alarm_values, (("cpu", 80), ("disk", 40)))

    def test_startup_sequence_adds_lists_and_saves_alarm(self):
        self.menu.args = ["1", "disk", "40", "3", "5"]
        output = StringIO()

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(output):
                self.menu.start()

        self.assertIn("Alarm tillagt: Alarm - type: disk, target: 40", output.getvalue())
        self.assertIn("1. Alarm - type: disk, target: 40", output.getvalue())
        self.assertEqual(
            self.alarm_path.read_text(encoding="utf-8"),
            "Alarm - type: disk, target: 40\n",
        )

    def test_adds_and_reloads_decimal_percentage_alarms(self):
        self.menu.args = [
            "1", "cpu", "20.5",
            "1", "ram", "45.25",
            "1", "disk", "99.9",
            "5",
        ]

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(StringIO()):
                self.menu.start()

        self.assertEqual(
            self.alarm_path.read_text(encoding="utf-8"),
            "Alarm - type: cpu, target: 20.5\n"
            "Alarm - type: ram, target: 45.25\n"
            "Alarm - type: disk, target: 99.9\n",
        )
        self.assertEqual(
            [(alarm.type, alarm.target) for alarm in self.menu._load_alarms()],
            [("cpu", 20.5), ("ram", 45.25), ("disk", 99.9)],
        )

    def test_alarm_percentages_include_zero_and_one_hundred(self):
        self.menu.args = [
            "1", "cpu", "0",
            "1", "ram", "100.0",
            "5",
        ]

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(StringIO()):
                self.menu.start()

        self.assertEqual(
            [(alarm.type, alarm.target) for alarm in self.menu._load_alarms()],
            [("cpu", 0.0), ("ram", 100.0)],
        )

    def test_rejects_alarm_percentages_outside_zero_to_one_hundred(self):
        self.menu.args = [
            "1", "cpu", "-0.1",
            "1", "ram", "100.1",
            "5",
        ]
        output = StringIO()

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(output):
                self.menu.start()

        self.assertEqual(self.menu._load_alarms(), [])
        self.assertEqual(
            output.getvalue().count("Target must be between 0 and 100"),
            2,
        )

    def test_monitor_reads_alarms_saved_by_the_menu(self):
        self.menu.args = [
            "1", "cpu", "20.5",
            "1", "ram", "45.25",
            "1", "disk", "99.9",
            "4", "6",
        ]
        loaded_alarms = []

        def capture_alarms(monitor):
            loaded_alarms.extend(monitor.getAlarms())
            monitor.alarms = monitor.getAlarmsObj(loaded_alarms)

        with patch("menu.Monitor.start", new=capture_alarms):
            with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
                with redirect_stdout(StringIO()):
                    self.menu.start()

        self.assertEqual(
            [(alarm.type, alarm.target) for alarm in loaded_alarms],
            [("cpu", 20.5), ("ram", 45.25), ("disk", 99.9)],
        )
        self.assertEqual(
            self.alarm_path.read_text(encoding="utf-8"),
            "Alarm - type: cpu, target: 20.5\n"
            "Alarm - type: ram, target: 45.25\n"
            "Alarm - type: disk, target: 99.9\n",
        )

    def test_loads_sorts_removes_and_saves_alarms(self):
        self.alarm_path.write_text(
            "Alarm - type: ram, target: 50\n"
            "Alarm - type: cpu, target: 90\n"
            "Alarm - type: cpu, target: 20\n",
            encoding="utf-8",
        )
        self.menu.args = ["3", "2", "2", "5"]
        output = StringIO()

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(output):
                self.menu.start()

        displayed = output.getvalue()
        self.assertLess(
            displayed.index("1. Alarm - type: cpu, target: 20"),
            displayed.index("2. Alarm - type: cpu, target: 90"),
        )
        self.assertLess(
            displayed.index("2. Alarm - type: cpu, target: 90"),
            displayed.index("3. Alarm - type: ram, target: 50"),
        )
        self.assertIn("Alarm borttaget: Alarm - type: cpu, target: 90", displayed)
        self.assertEqual(
            self.alarm_path.read_text(encoding="utf-8"),
            "Alarm - type: ram, target: 50\n"
            "Alarm - type: cpu, target: 20\n",
        )

    def test_invalid_choice_reprompts(self):
        self.menu.args = ["invalid", "5", "6"]
        output = StringIO()

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(output):
                self.menu.start()

        self.assertIn("Ogiltigt val", output.getvalue())
        self.assertIn("Larm-konfigurationssystemet avslutas.", output.getvalue())

    def test_incomplete_startup_sequence_exits_without_prompting(self):
        self.menu.args = ["1"]
        output = StringIO()

        with patch("builtins.input", side_effect=AssertionError("Unexpected prompt")):
            with redirect_stdout(output):
                self.menu.start()

        self.assertIn("Startup-valen tog slut innan programmet avslutades.", output.getvalue())
        self.assertEqual(self.alarm_path.read_text(encoding="utf-8"), "")

    def test_interactive_input_is_used_when_no_startup_choices(self):
        with patch("builtins.input", side_effect=["5", "6"]) as mock_input:
            with redirect_stdout(StringIO()):
                self.menu.start()

        self.assertEqual(mock_input.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in mock_input.call_args_list],
            ["Välj ett alternativ: ", "Välj ett alternativ: "],
        )
        self.assertEqual(self.alarm_path.read_text(encoding="utf-8"), "")


if __name__ == "__main__":
    unittest.main()
