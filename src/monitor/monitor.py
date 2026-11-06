import sys
import psutil
import itertools
import time
from pathlib import Path
from alarm.alarm import Alarm
from logger.logger import Logger
from typing import Literal, Callable
from datetime import datetime, timedelta
from tools.tools import Tools
from logger.logger import Logger

type AlarmType = Literal['cpu', 'ram', 'disk']
type ParameterState = dict[Literal['current', 'limit'], int | float]
type SystemState = dict[AlarmType, ParameterState]

yesNoOptions = {
  '0': {
    'text': 'No',
  },
  '1': {
    'text': 'Yes',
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
    self.alarms = []
    """
    to measure cpu it is necessary provide measuring time
    if there is cpu alarm it stop the monitoring loop for this time
    in case there is no cpu alarm it is necessary to use time.sleep
    hasCpuAlarm attribute help with this in the monitoring loop
    """
    self.hasCpuAlarm = False

  def start(self):
    self.log('monitor started')
    self.loadAlarms()
    time = self.getMonitoringTime()
    self.startMonitor(time)

  def loadAlarms(self):
    answer = self.tools.requestAnswer(
      yesNoOptions,
      self.messages['load_alarms']
    )

    if answer:
      self.getAlarms()

  def getMonitoringTime(self):
    answer = self.tools.requestAnswer(
      yesNoOptions,
      self.messages['set_time']
    )

    if not answer:
      return 0

    return self.tools.requestNumber()
  
  """check alarms file and get alarms"""
  def getAlarms(self):
    with self.alarm_path.open('r') as file:
      data = file.readlines()
      self.alarms = tuple(Alarm(line.strip()) for line in data)
      self.hasCpuAlarm = self.checkCpuAlarm()
  
  """check if cpu alarm exists"""
  def checkCpuAlarm(self):
    for alarm in self.alarms:
      if alarm.type == 'cpu':
        return True
    return False
  
  """takes monitoring time in seconds, if not provided permanent monitor"""
  def startMonitor(self, seconds: int = None):
    """in case seconds provided end monitoring time counting down"""
    if seconds:
      now = datetime.now()
      end = now + timedelta(seconds=seconds)
    """if no time provided monitor runs until user stop it"""
    while now <= end if seconds else True:
      self.monitorSystem()
      """
      pu demands time. the time 1 sec by default. if cpu alarm is not set
      this makes the loop slower
      """
      if not self.hasCpuAlarm:
        time.sleep(1)
      now = datetime.now()

  """gather information about the system and log it"""
  def monitorSystem(self):
    state = self.getSystemState()
    self.updateConsole(state)
    for key in state.keys():
      self.logData(key, state[key]['current'], state[key]['limit'])

  """change spinner in the console"""
  def updateConsole(self, state: SystemState):
    sys.stdout.write(
       f"\r\033[K\033[32m {next(self.spinner)} {self.getConsoleStr(state)} \033[0m"
    )
    sys.stdout.flush()

  def getConsoleStr(self, state:SystemState):
    res = ''
    for type, item in state.items():
      res += f'{self.getColor(item)}{self.getParamStr(type, item)}{self.colors['reset']}'

    return res

  def getColor(self, state: ParameterState) -> str:
    if state['limit'] == False: return self.colors['reset']

    delta = state['limit'] - state['current']
    if delta <= self.alarm_level:
      return f'{self.colors['red']} ALARM: '
    elif delta <= self.warn_level:
      return f'{self.colors['yellow']} WARN: '

    return self.colors['reset']
    

  def getParamStr(self, type, state: ParameterState) -> str:
    return f'{type} - current: {state['current']}{self.getLimitStr(state)} '

  def getLimitStr(self,state: ParameterState)-> str:
    return '' if state['limit'] == False else f', limit: {state["limit"]}.'

  """logg data in file if the path provided, otherwise log in the console"""
  def logData(self, alarmType: str, state: int | float, limit: int | float):
    if not self.logger: return

    logFn = self.logger.log if limit == False else self.getLogFnByDelta(limit - state)
    logFn(
      self.getLogStr(alarmType, state, limit)
    )

  """chose which funktion is used normal log, warn log or alarm log"""
  def getLogFnByDelta(self, delta: int | float) -> Callable[[str], None]:
    if delta <= self.alarm_level:
      return self.logger.alarm
    elif delta <= self.warn_level:
      return self.logger.warn
    return self.logger.log

  """returns correct information string for logging """
  def getLogStr(self, alarmType: str, state: int | float, limit: int | float) -> str:
    if limit == False:
      return self.noAlarmLogStr.format(alarmType=alarmType, state=state)
    return self.logStr.format(alarmType=alarmType, state=state, limit=limit)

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
        'limit': self.getLimit('cpu'),
      },
      'ram': {
        'current': self.getRam(),
        'limit': self.getLimit('ram'),
      },
      'disk': {
        'current': self.getDisk(),
        'limit': self.getLimit('disk'),
      },
    }

  def getLimit(self, alarmType):
    for alarm in self.alarms:
      if alarm.type == alarmType:
        return alarm.target
    return False

  def log(self, message):
    if self.logger:
      self.logger.logPrefix(
        'monitor',
        message
      )


# m = Monitor(
#   (Path.cwd() / 'alarms' / 'alarms.txt' ),
#   Logger(Path.cwd())
# )
# m.start()
# m.startMonitor(10)
