"""Keep an emulator's saved capture valid, and keep the device list's Refresh from waiting on emulators that are not running.

Upstream's Refresh dials every installed emulator and reads every process's command line, so each one waited seconds. Its saved
capture method is also shared by every kind of device, so one left from the PC game window would stop an emulator from connecting.
"""

from ok import Logger

from src.en.framework import import_ui

logger = Logger.get_logger(__name__)

# Installed emulators are reached on the loopback address. A phone on the network is not, and is always dialled.
# Windows refuses a dial to a closed loopback port only after ~2.1s, measured per closed emulator.
LOOPBACK = "127.0.0.1:"
# Where an emulator's adb port listens.
LISTEN_HOSTS = ("127.0.0.1", "0.0.0.0")

_patched = False


def listening_ports():
    """Read which local TCP ports something is listening on (~0.5ms).

    Returns:
        The set of port numbers, or None when the port table cannot be read.
    """
    import psutil

    try:
        return {connection.laddr.port for connection in psutil.net_connections(kind="tcp4")
                if connection.status == psutil.CONN_LISTEN and connection.laddr.ip in LISTEN_HOSTS}
    except Exception as e:
        logger.warning(f"could not read the listening ports, so emulators are dialled as usual: {e}")
        return None


def dialling_only_listening(original, read_ports):
    """Wrap `DeviceManager.adb_connect` so an emulator's address is dialled only while its port is listening.

    Not dialling still checks adb's own device list, so an emulator adb already holds is found.

    Args:
        original: The framework's `adb_connect`.
        read_ports: Reads the listening ports, as `listening_ports` does.

    Returns:
        The wrapped method.
    """
    def adb_connect(self, addr, try_connect=True):
        if try_connect and str(addr).startswith(LOOPBACK):
            ports = read_ports()
            port = str(addr)[len(LOOPBACK):]
            if ports is not None and port.isdigit() and int(port) not in ports:
                try_connect = False
        return original(self, addr, try_connect)

    return adb_connect


def emulator_exes(processes):
    """Yield the executable of every running emulator, reading a path only for a process whose name is an emulator's.

    Upstream reads every process's command line instead, ~0.5s a Refresh on psutil 6 against ~5ms for the names.

    Args:
        processes: Processes as `psutil.process_iter(["name"])` yields them.

    Yields:
        The full path of each running emulator executable.
    """
    from ok.alas.emulator_windows import Emulator

    for process in processes:
        if not Emulator.is_emulator(process.info.get("name") or ""):
            continue
        try:
            yield process.exe()
        except Exception:
            # Gone, or not ours to read - upstream skips those too.
            continue


def running_emulators():
    """Stand in for `EmulatorManager.iter_running_emulator`, which upstream's emulator discovery calls.

    Yields:
        The full path of each running emulator executable.
    """
    import psutil

    yield from emulator_exes(psutil.process_iter(["name"]))


def dropping_a_pc_capture(original):
    """Wrap `DeviceManager.do_start` so a saved capture the emulator does not have falls back to ADB.

    Installs from when the PC client was supported can still have one saved, and connecting with it fails.

    Args:
        original: The framework's `do_start`.

    Returns:
        The wrapped method.
    """
    def do_start(self, notify=True):
        saved, usable = self.config.get("capture"), self.available_capture_methods()
        if usable and saved not in usable:
            logger.info(f"the saved capture {saved} is not one an emulator has, so {usable[0]} is used")
            self.config["capture"] = usable[0]
        return original(self, notify)

    return do_start


def chipping_the_emulator_capture(original, capture_options):
    """Wrap `ConnectionPill.update_from` so an emulator gets the capture chip the framework leaves out.

    Args:
        original: The framework's `update_from`.
        capture_options: The framework's reader of a device's capture methods.

    Returns:
        The wrapped method.
    """
    def update_from(self, device_manager):
        original(self, device_manager)
        device = device_manager.get_preferred_device() if device_manager else None
        if device is None or device.get("device") != "adb":
            return
        _, index, names = capture_options(device_manager, device)
        self.capture_chip.setText(names[index])
        self.capture_chip.setVisible(True)

    return update_from


def apply():
    """Drop a saved PC capture, dial only listening emulators, find running ones by name, and show their capture chip."""
    global _patched
    if _patched:
        return
    from ok.alas.emulator_windows import EmulatorManager
    from ok.device.DeviceManager import DeviceManager

    DeviceManager.do_start = dropping_a_pc_capture(DeviceManager.do_start)
    DeviceManager.adb_connect = dialling_only_listening(DeviceManager.adb_connect, listening_ports)
    EmulatorManager.iter_running_emulator = staticmethod(running_emulators)
    connection_pill = import_ui("shell.run_bar", "ConnectionPill")
    capture_options = import_ui("shell.connection", "capture_options")
    if connection_pill is not None and capture_options is not None:
        connection_pill.update_from = chipping_the_emulator_capture(connection_pill.update_from, capture_options)
    _patched = True
    logger.info("emulators are dialled only while listening, and a saved PC capture is dropped")
