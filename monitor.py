import sys
import psutil
import itertools
from pathlib import Path
from alarm import Alarm
from logger import Logger
from typing import Literal
from datetime import datetime, timedelta
from tools import Tools
from logger import Logger
import traceback

type AlarmType = Literal['cpu', 'ram', 'disk']
type ParameterState = dict[Literal['current', 'limits'], int | float]
type SystemState = dict[AlarmType, ParameterState]
type Alarms = dict[AlarmType, list[Alarm]]

yesNoOptions = {
  '0': {
    'text': 'No',
  },
  '1': {
    'text': 'Yes',
  },
}

menuOptions = {
  '0': {
    'text': 'Exit',
  },
  '1': {
    'text': 'Load alarms',
  },
  '2': {
    'text': 'Start monitoring',
  },
}

class Monitor:
  """the set of symbols that are shown in the console during monitoring"""
  spinner = itertools.cycle(['─', '╲', '│', '╱'])
  logStr = '{alarmType} - current: {state}, limit: {limit}'
  noAlarmLogStr = '{alarmType} - current: {state}'
  tools = Tools()
  messages = {
    'load_alarms': 'Do you want to load alarms?',
    'set_time': 'Do you want to set monitoring time, if no, infinity monitor is set',
    'get_time': 'Provide monitoring time',
  }
  colors = {
    'green': "\033[32m",
    'yellow': "\033[33m",
    'red': "\033[31m",
    'reset': "\033[0m",
  }
  """
  alarm_path - path to alarm file
  log_path - path to log folder
  monitor_interval - spu demands monitoring interval in seconds
  alarm_level and warn_level - used to define with what kind of prefix information is logged to the logg file
  while monitoring delta between current value and alarm value is counting down.
  if delta is more than warn_level logging with no prefix used
  if delta <= warn_level and delta > alarm_level - warn prefix used
  if delta <= alarm_level - alarm prefix used
  """
  def __init__(
      self,
      alarm_path: Path,
      logger: Logger = None,
      monitor_interval = 1,
      alarm_level = 0,
      warn_level = 10
    ):
    self.alarm_path = alarm_path
    self.logger = logger
    self.monitor_interval = monitor_interval
    self.warn_level = warn_level
    self.alarm_level = alarm_level
    self.alarms = None
    """
    to measure cpu it is necessary provide measuring time
    if there is cpu alarm it stop the monitoring loop for this time
    in case there is no cpu alarm it is necessary to use time.sleep
    hasCpuAlarm attribute help with this in the monitoring loop
    """
    self.hasCpuAlarm = False

  """
  strats monitor, run monitor menu, retrieve alarms if user choses
  request monitoring time and run the monitor
  """
  def start(self):
    self.log('monitor started')
    """load alarms automatically"""
    self.loadAlarms()
    try:
      while True:
        res = self.startMenu()
        self.log(f'chosen option {res} = {menuOptions[str(res)]['text']}')
        if res == 0: return
        if res == 1: self.loadAlarms()
        if res == 2: self.goMonitor()
    except KeyboardInterrupt:
      self.log('User has interrupted monitoring system')
      print('Monitor is interrupted')
      return
    except Exception as e:
      self.logError(e)
      raise

  """print menu and request user choice"""
  def startMenu(self):
    return self.tools.requestAnswer(
      menuOptions,
      'chose an option'
    )

  """log errors"""
  def logError(self, err):
    self.log(f'Error: {err}')
    self.log(
      self.getTraceBackText(err)
    )

  """
  starts monitoring
  """
  def goMonitor(self):
    try:
      """"request monitoring time"""
      time = self.getMonitoringTime()
      self.startMonitor(time)
    except KeyboardInterrupt:
      self.log('User has stopped monitoring')
      print('Monitor is stopped')
    except Exception as e:
      self.logError(e)
      raise
    print('Monitor finished')
    self.log('Monitor finished')
  
  """
  returns traceback text for logging
  """
  def getTraceBackText(self, e: Exception) -> str:
    return "".join(
      traceback.format_exception(type(e), e, e.__traceback__)
    )
  
  """
  starts menu with no -yes options.
  starts menu, dialog if user wants load alarms
  """
  def loadAlarms(self):
    self.alarms = self.getAlarmsObj(
      self.getAlarms()
    )

  """
  requests user's decision if user wants provide monitoring tme
  """
  def getMonitoringTime(self):
    answer = self.tools.requestAnswer(
      yesNoOptions,
      self.messages['set_time']
    )

    if not answer:
      return 0
    print('provide monitoring time in seconds')
    return self.tools.requestNumber()

  """
  takes a list of alarms return object where keys are alarms types
  values are alarms. the function sorts alarms
  """
  def getAlarmsObj(self, alarms: list[Alarm]) -> Alarms:
    if not len(alarms): return None

    alarmsObj: Alarms = {}
    for alarm in alarms:
      if not alarm.type in alarmsObj:
        alarmsObj[alarm.type] = []
      alarmsObj[alarm.type].append(alarm)
    return self.sortAlarms(alarmsObj)

  """
  takes alarms object 
  replace alarms with alarm.target (limit value)
  and sorts the alarm in each key
  """
  def sortAlarms(self, alarmsObj: Alarms) -> Alarms:
    for key, alarms in alarmsObj.items():
      alarmsObj[key] = list({
        alarm.target for alarm in alarms
      })
      alarmsObj[key].sort()
    return alarmsObj

  """check alarms file and get alarms"""
  def getAlarms(self) -> list[Alarm]:
    with self.alarm_path.open('r') as file:
      data = file.readlines()
      alarms = list(Alarm(line.strip()) for line in data)
      return alarms
  
  """takes monitoring time in seconds, if not provided permanent monitor"""
  def startMonitor(self, seconds: int = None):
    """in case seconds provided end monitoring time counting down"""
    if seconds:
      now = datetime.now()
      end = now + timedelta(seconds=seconds)
    """if no time provided monitor runs until user stop it"""
    while now <= end if seconds else True:
      self.monitorSystem()
      now = datetime.now()

  """gather information about the system and log it"""
  def monitorSystem(self):
    state = self.getSystemState()
    self.updateConsole(state)
    self.logState(state)

  """
  log the system state into the log file
  """
  def logState(self, state: SystemState):
    for key, item in state.items():
      self.log(f'{key}: current: {item['current']}')
      self.log(f'{key}: limits: {', '.join(map(str, item['limits']))}')

  """change spinner in the console"""
  def updateConsole(self, state: SystemState):
    """clear the console and move to cursor to the start"""
    sys.stdout.write("\033[2J\033[H")
    """add information"""
    sys.stdout.write(
       f"\r\033[K\033[32m {next(self.spinner)} Monitoring \033[0m\n"
       f'Current: {self.getCurrent(state)}\n'
       'Limits:\n'
       f'{self.getLimits(state)}'
    )
    """force print"""
    sys.stdout.flush()

  """
  compound current value of the system state as a string for logging
  """
  def getCurrent(self, state: SystemState) -> str:
    res = ''
    for key in state.keys():
      res += f'{key}: {state[key]["current"]}. '
    return res

  """
  compound alarm.targets values as a string for logging
  """
  def getLimits(self, state: SystemState) -> str :
    res = ''
    for key, item in state.items():
      res += f'{key}: {', '.join(self.getColoredLimits(item['current'], item["limits"]))}\n'
    return res

  """
  adds colors to alarms targets according to 
  how close the current values for alarm limit logging
  """
  def getColoredLimits(self, current: int | float,  limits: list[int | float]) -> list[str]:
    res = list()
    for limit in limits:
      delta = limit - current
      res.append(f'{self.getColor(delta)}{limit}{self.colors['reset']}')
    return res

  """"
  returns a color from colors dict according to delta
  """
  def getColor(self, delta: int | float) -> str:
    if delta <= self.alarm_level:
      return self.colors['red']
    elif delta <= self.warn_level:
      return self.colors['yellow']

    return self.colors['reset']

  """returns current cpu state"""
  def getCpu(self) -> float:
    return psutil.cpu_percent(interval=self.monitor_interval)

  """returns current ram state"""
  def getRam(self) -> float:
    return psutil.virtual_memory().percent

  """returns current disk state"""
  def getDisk(self) -> float:
    return psutil.disk_usage('/').percent

  """
  gather all the information about the system to the system state dict.
  keys -> alarm types
  """
  def getSystemState(self) -> SystemState:
    return {
      'cpu': {
        'current': self.getCpu(),
        'limits': self.getLimit('cpu'),
      },
      'ram': {
        'current': self.getRam(),
        'limits': self.getLimit('ram'),
      },
      'disk': {
        'current': self.getDisk(),
        'limits': self.getLimit('disk'),
      },
    }

  """
  returns requested type
  """
  def getLimit(self, alarmType: str) -> list[Alarm]:
    if self.alarms:
      return self.alarms[alarmType] if alarmType in self.alarms else []
    return []

  """
  use logger
  """
  def log(self, message: str):
    if self.logger:
      self.logger.logPrefix(
        'monitor',
        message
      )

"""
runs monitor if it is run separately
"""
if __name__ == '__main__':
  m = Monitor(
    (Path.cwd() / 'alarms' / 'alarms.txt' ),
    Logger(Path.cwd())
  )
  m.start()
