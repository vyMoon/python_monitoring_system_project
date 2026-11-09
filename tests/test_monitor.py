import sys
from pathlib import Path
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitor.monitor import Monitor, yesNoOptions


def get_monitor():
  return Monitor(Path('alarms.txt'))


def test_start():
  monitor = get_monitor()

  monitor.log = Mock()
  monitor.loadAlarms = Mock()
  monitor.getMonitoringTime = Mock(return_value=5)
  monitor.startMonitor = Mock()

  monitor.start()

  monitor.log.assert_called_once_with('monitor started')
  monitor.loadAlarms.assert_called_once()
  monitor.getMonitoringTime.assert_called_once()
  monitor.startMonitor.assert_called_once_with(5)


def test_load_alarms():
  monitor = get_monitor()

  with patch.object(monitor.tools, 'requestAnswer', return_value=True) as mock_answer:
    monitor.getAlarms = Mock(return_value=['alarm'])
    monitor.getAlarmsObj = Mock(return_value={'cpu': [80]})

    monitor.loadAlarms()

    mock_answer.assert_called_once_with(
      yesNoOptions,
      monitor.messages['load_alarms']
    )

  monitor.getAlarms.assert_called_once()
  monitor.getAlarmsObj.assert_called_once_with(['alarm'])
  assert monitor.alarms == {'cpu': [80]}


def test_load_alarms_without_loading():
  monitor = get_monitor()

  with patch.object(monitor.tools, 'requestAnswer', return_value=False) as mock_answer:
    monitor.getAlarms = Mock()

    monitor.loadAlarms()

    mock_answer.assert_called_once_with(
      yesNoOptions,
      monitor.messages['load_alarms']
    )

  monitor.getAlarms.assert_not_called()
  assert monitor.alarms is None


def test_get_monitoring_time():
  monitor = get_monitor()

  with patch.object(monitor.tools, 'requestAnswer', return_value=True) as mock_answer:
    with patch.object(monitor.tools, 'requestNumber', return_value=30) as mock_number:
      result = monitor.getMonitoringTime()

  mock_answer.assert_called_once_with(
    yesNoOptions,
    monitor.messages['set_time']
  )
  mock_number.assert_called_once()
  assert result == 30


def test_get_monitoring_time_without_time():
  monitor = get_monitor()

  with patch.object(monitor.tools, 'requestAnswer', return_value=False) as mock_answer:
    with patch.object(monitor.tools, 'requestNumber') as mock_number:
      result = monitor.getMonitoringTime()

  mock_answer.assert_called_once_with(
    yesNoOptions,
    monitor.messages['set_time']
  )
  mock_number.assert_not_called()
  assert result == 0


def test_get_alarms():
  with TemporaryDirectory() as directory:
    alarm_path = Path(directory) / 'alarms.txt'
    alarm_path.write_text('cpu alarm\nram alarm\n', encoding='utf-8')

    monitor = Monitor(alarm_path)

    with patch('monitor.monitor.Alarm', side_effect=lambda line: line) as mock_alarm:
      result = monitor.getAlarms()

  assert result == ['cpu alarm', 'ram alarm']
  assert mock_alarm.call_args_list == [
    call('cpu alarm'),
    call('ram alarm')
  ]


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


def test_get_cpu():
  monitor = get_monitor()

  with patch('monitor.monitor.psutil.cpu_percent', return_value=25.5) as mock_cpu:
    result = monitor.getCpu()

  mock_cpu.assert_called_once_with(interval=monitor.monitor_interval)
  assert result == 25.5


def test_get_ram():
  monitor = get_monitor()

  with patch(
    'monitor.monitor.psutil.virtual_memory',
    return_value=SimpleNamespace(percent=45.5)
  ):
    assert monitor.getRam() == 45.5


def test_get_disk():
  monitor = get_monitor()

  with patch(
    'monitor.monitor.psutil.disk_usage',
    return_value=SimpleNamespace(percent=65.5)
  ) as mock_disk:
    result = monitor.getDisk()

  mock_disk.assert_called_once_with('/')
  assert result == 65.5


def test_get_system_state():
  monitor = get_monitor()
  monitor.alarms = {
    'cpu': [80],
    'ram': [90],
    'disk': [95]
  }

  monitor.getCpu = Mock(return_value=20)
  monitor.getRam = Mock(return_value=30)
  monitor.getDisk = Mock(return_value=40)

  result = monitor.getSystemState()

  assert result == {
    'cpu': {'current': 20, 'limits': [80]},
    'ram': {'current': 30, 'limits': [90]},
    'disk': {'current': 40, 'limits': [95]}
  }


def test_get_current():
  monitor = get_monitor()

  state = {
    'cpu': {'current': 20, 'limits': [80]},
    'ram': {'current': 30, 'limits': [90]},
    'disk': {'current': 40, 'limits': [95]}
  }

  assert monitor.getCurrent(state) == 'cpu: 20. ram: 30. disk: 40. '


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

  result = monitor.getLimits(state)

  expected = (
    f"cpu: {monitor.colors['red']}45{monitor.colors['reset']}, "
    f"{monitor.colors['yellow']}55{monitor.colors['reset']}\n"
    f"ram: {monitor.colors['reset']}60{monitor.colors['reset']}\n"
  )

  assert result == expected


def test_log_state():
  monitor = get_monitor()
  monitor.log = Mock()

  state = {
    'cpu': {'current': 50, 'limits': [60, 80]},
    'ram': {'current': 30, 'limits': [70]}
  }

  monitor.logState(state)

  assert monitor.log.call_args_list == [
    call('cpu: current: 50'),
    call('cpu: limits: 60, 80'),
    call('ram: current: 30'),
    call('ram: limits: 70')
  ]


def test_update_console():
  monitor = get_monitor()
  monitor.spinner = iter(['x'])

  state = {
    'cpu': {'current': 50, 'limits': []}
  }

  output = StringIO()

  with patch('monitor.monitor.sys.stdout', output):
    monitor.updateConsole(state)

  result = output.getvalue()

  assert '\033[2J\033[H' in result
  assert 'Monitoring' in result
  assert 'Current:' in result
  assert 'cpu: 50.' in result
  assert 'Limits:' in result


def test_monitor_system():
  monitor = get_monitor()

  state = {'cpu': {'current': 50, 'limits': [80]}}

  monitor.getSystemState = Mock(return_value=state)
  monitor.updateConsole = Mock()
  monitor.logState = Mock()

  monitor.monitorSystem()

  monitor.getSystemState.assert_called_once()
  monitor.updateConsole.assert_called_once_with(state)
  monitor.logState.assert_called_once_with(state)


def test_start_monitor():
  monitor = get_monitor()

  start_time = datetime(2025, 1, 1, 12, 0, 0)

  with patch('monitor.monitor.datetime') as mock_datetime:
    mock_datetime.now.side_effect = [
      start_time,
      start_time + timedelta(seconds=2)
    ]

    monitor.monitorSystem = Mock()
    monitor.startMonitor(1)

  monitor.monitorSystem.assert_called_once()


def test_log_without_logger():
  monitor = get_monitor()
  monitor.log('test message')


def test_log_with_logger():
  logger = Mock()
  monitor = Monitor(Path('alarms.txt'), logger=logger)

  monitor.log('test message')

  logger.logPrefix.assert_called_once_with(
    'monitor',
    'test message'
  )


if __name__ == '__main__':
  tests = [
    test_start,
    test_load_alarms,
    test_load_alarms_without_loading,
    test_get_monitoring_time,
    test_get_monitoring_time_without_time,
    test_get_alarms,
    test_get_alarms_obj,
    test_get_alarms_obj_empty,
    test_sort_alarms,
    test_get_limit,
    test_get_cpu,
    test_get_ram,
    test_get_disk,
    test_get_system_state,
    test_get_current,
    test_get_color,
    test_get_colored_limits,
    test_get_limits,
    test_log_state,
    test_update_console,
    test_monitor_system,
    test_start_monitor,
    test_log_without_logger,
    test_log_with_logger
  ]

  for test in tests:
    test()
    print(f'{test.__name__}: OK')

  print(f'\nAll {len(tests)} tests passed successfully')