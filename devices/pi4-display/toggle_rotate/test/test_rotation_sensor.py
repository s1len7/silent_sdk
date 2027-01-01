import sys
from pathlib import Path

from gpiozero import DigitalInputDevice
from signal import pause

# silent_log.py 복사본은 부모 폴더(toggle_rotate)에 있다. 없으면 print로 계속한다.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import silent_log
    silent_log.configure(module="test_rotation_sensor", file="")
except ImportError:
    silent_log = None


def log(level, msg):
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        print(msg)


SENSOR_PIN = 17  # BCM GPIO17 = 물리 핀 11번
# SENSOR_PIN = 3  # BCM GPIO17 = 물리 핀 5번


sensor = DigitalInputDevice(
    SENSOR_PIN,
    pull_up=True
)


def sensor_changed():
    value = sensor.value

    if value:
        log("info", "Sensor value: 1 -> Rotation: 180 degree")
    else:
        log("info", "Sensor value: 0 -> Rotation: 0 degree")


sensor.when_activated = sensor_changed
sensor.when_deactivated = sensor_changed

log("info", "Rotation sensor test started")
pause()