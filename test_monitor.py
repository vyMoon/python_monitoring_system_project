import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitor import Monitor


def get_monitor():
  return Monitor(Path('alarms.txt'))


# ALARMS

def test_get_alarms():
  with TemporaryDirectory() as directory:
    alarm_path = Path(directory) / 'alarms.txt'
    alarm_path.write_text(
      'cpu alarm\nram alarm\n',
      encoding='utf-8'
    )

    monitor = Monitor(alarm_path)

    with patch('monitor.Alarm', side_effect=lambda line: line) as mock:
      result = monitor.getAlarms()

  assert result == ['cpu alarm', 'ram alarm']
  assert mock.call_count == 2


def test_get_alarms_obj():
  monitor = get_monitor()

  alarms = [
    SimpleNamespace(type='cpu', target=80),
    SimpleNamespace(type='cpu', target=60),
    SimpleNamespace(type='ram', target=90),
    SimpleNamespace(type='cpu', target=80)
  ]

  result = monitor.getAlarmsObj(alarms)

  assert result == {
    'cpu': [60, 80],
    'ram': [90]
  }


def test_get_alarms_obj_empty():
  monitor = get_monitor()

  assert monitor.getAlarmsObj([]) is None


def test_sort_alarms():
  monitor = get_monitor()

  alarms = {
    'cpu': [
      SimpleNamespace(target=80),
      SimpleNamespace(target=50),
      SimpleNamespace(target=70)
    ],
    'ram': [
      SimpleNamespace(target=90),
      SimpleNamespace(target=60)
    ]
  }

  result = monitor.sortAlarms(alarms)

  assert result == {
    'cpu': [50, 70, 80],
    'ram': [60, 90]
  }


def test_get_limit():
  monitor = get_monitor()

  monitor.alarms = {
    'cpu': [50, 80],
    'ram': [70]
  }

  assert monitor.getLimit('cpu') == [50, 80]
  assert monitor.getLimit('ram') == [70]
  assert monitor.getLimit('disk') == []


def test_get_limit_without_alarms():
  monitor = get_monitor()

  assert monitor.getLimit('cpu') == []


# SYSTEM INFORMATION

def test_get_cpu():
  monitor = get_monitor()

  with patch('monitor.psutil.cpu_percent', return_value=25.5):
    assert monitor.getCpu() == 25.5


def test_get_ram():
  monitor = get_monitor()

  with patch(
    'monitor.psutil.virtual_memory',
    return_value=SimpleNamespace(percent=45.5)
  ):
    assert monitor.getRam() == 45.5


def test_get_disk():
  monitor = get_monitor()

  with patch(
    'monitor.psutil.disk_usage',
    return_value=SimpleNamespace(percent=65.5)
  ):
    assert monitor.getDisk() == 65.5


def test_get_system_state():
  monitor = get_monitor()

  monitor.alarms = {
    'cpu': [80],
    'ram': [90],
    'disk': [95]
  }

  monitor.getCpu = lambda: 20
  monitor.getRam = lambda: 30
  monitor.getDisk = lambda: 40

  result = monitor.getSystemState()

  assert result == {
    'cpu': {'current': 20, 'limits': [80]},
    'ram': {'current': 30, 'limits': [90]},
    'disk': {'current': 40, 'limits': [95]}
  }


# STATE FORMATTING

def test_get_current():
  monitor = get_monitor()

  state = {
    'cpu': {'current': 20, 'limits': [80]},
    'ram': {'current': 30, 'limits': [90]},
    'disk': {'current': 40, 'limits': [95]}
  }

  assert monitor.getCurrent(state) == (
    'cpu: 20. ram: 30. disk: 40. '
  )


def test_get_color():
  monitor = get_monitor()

  assert monitor.getColor(0) == monitor.colors['red']
  assert monitor.getColor(-5) == monitor.colors['red']
  assert monitor.getColor(5) == monitor.colors['yellow']
  assert monitor.getColor(10) == monitor.colors['yellow']
  assert monitor.getColor(15) == monitor.colors['reset']


def test_get_colored_limits():
  monitor = get_monitor()

  result = monitor.getColoredLimits(50, [45, 55, 70])

  assert result == [
    f"{monitor.colors['red']}45{monitor.colors['reset']}",
    f"{monitor.colors['yellow']}55{monitor.colors['reset']}",
    f"{monitor.colors['reset']}70{monitor.colors['reset']}"
  ]


def test_get_limits():
  monitor = get_monitor()

  state = {
    'cpu': {'current': 50, 'limits': [45, 55]},
    'ram': {'current': 30, 'limits': [60]}
  }

  expected = (
    f"cpu: {monitor.colors['red']}45{monitor.colors['reset']}, "
    f"{monitor.colors['yellow']}55{monitor.colors['reset']}\n"
    f"ram: {monitor.colors['reset']}60{monitor.colors['reset']}\n"
  )

  assert monitor.getLimits(state) == expected


# LOG STATE

def test_log_state():
  monitor = get_monitor()
  messages = []

  monitor.log = lambda message: messages.append(message)

  state = {
    'cpu': {'current': 50, 'limits': [60, 80]},
    'ram': {'current': 30, 'limits': [70]}
  }

  monitor.logState(state)

  assert messages == [
    'cpu: current: 50',
    'cpu: limits: 60, 80',
    'ram: current: 30',
    'ram: limits: 70'
  ]


# RUN TESTS

if __name__ == '__main__':
  tests = [
    test_get_alarms,
    test_get_alarms_obj,
    test_get_alarms_obj_empty,
    test_sort_alarms,
    test_get_limit,
    test_get_limit_without_alarms,
    test_get_cpu,
    test_get_ram,
    test_get_disk,
    test_get_system_state,
    test_get_current,
    test_get_color,
    test_get_colored_limits,
    test_get_limits,
    test_log_state
  ]

  for test in tests:
    test()
    print(f'{test.__name__}: OK')

  print(f'\nAll {len(tests)} tests passed successfully')