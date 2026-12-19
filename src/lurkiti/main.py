#!/usr/bin/env python3
import os
import sys
import logging
import argparse
import threading
import traceback
import faulthandler
from pathlib import Path
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox
from streamlink.exceptions import StreamlinkError, NoPluginError

try:
  import syslog
except ImportError:  ## not available on Windows
  syslog = None

from lurkiti import __version__
from lurkiti.ui.trayicon import TrayIcon
from lurkiti.session import load_sl_user_stuff
from lurkiti.command import configure_child_reaping

log = logging.getLogger(__name__)

os.environ.setdefault('QT_QPA_ORG_NAME', 'Lurkiti')
os.environ.setdefault('QT_QPA_APPLICATION_NAME', 'Lurkiti')
os.environ.setdefault('QT_LOGGING_RULES', 'qt.qpa.services=false')


def setup_logging(args) -> None:
  logging.basicConfig(
    level=getattr(logging, args.log_level.upper(), logging.INFO),
    format='%(asctime)s - %(levelname)s - %(name)s - %(message)s'
  )
  if args.denoise_logging:
    logging.getLogger('urllib3').setLevel(logging.WARNING)
    logging.getLogger('charset_normalizer').setLevel(logging.WARNING)

def _stderr_is_journal() -> bool:
  '''True when stderr is a systemd journal stream (JOURNAL_STREAM is "dev:inode" of that stream).'''
  try:
    st = os.fstat(sys.stderr.fileno())
    return os.environ.get('JOURNAL_STREAM') == f'{st.st_dev}:{st.st_ino}'
  except (AttributeError, OSError, ValueError):
    return False

def report_crash(header: str, exc_type, exc_value, exc_tb) -> None:
  '''
  Write an uncaught exception to stderr and, unless stderr already feeds the
  journal (or writing to it failed), to the system log too. Deliberately avoids
  the logging module and must never raise, so the traceback survives even when
  the app is about to die.
  '''
  text = header + '\n' + ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
  written = False
  try:
    sys.stderr.write(text)
    sys.stderr.flush()
    written = _stderr_is_journal()
  except Exception:
    pass
  if not written and syslog is not None:
    try:
      syslog.openlog('lurkiti', syslog.LOG_PID, syslog.LOG_USER)
      syslog.syslog(syslog.LOG_CRIT, text)
    except Exception:
      pass

def excepthook(exc_type, exc_value, exc_tb):
  report_crash(f'Uncaught exception {exc_type.__name__}', exc_type, exc_value, exc_tb)
  try:
    msg = f"{exc_value}"
    if issubclass(exc_type, NoPluginError):
      msg = "No Streamlink plugin found for this stream."
    elif issubclass(exc_type, StreamlinkError):
      msg = f"Streamlink error '{exc_value}'"
    else:
      msg = f"Error '{exc_value or exc_type}'"
    QMessageBox.critical(None, "Lurkiti Error", msg)
  except Exception:
    report_crash('Failed to show the error dialog', *sys.exc_info())

def thread_excepthook(args: threading.ExceptHookArgs) -> None:
  ## No dialog here: Qt widgets must only be touched from the GUI thread.
  name = args.thread.name if args.thread else 'unknown'
  report_crash(f'Uncaught exception in thread {name}', args.exc_type, args.exc_value, args.exc_traceback)

def enable_faulthandler() -> None:
  '''Dump all threads' Python stacks to stderr on native crashes (segfault, abort).'''
  try:
    faulthandler.enable(file=sys.stderr, all_threads=True)
  except (AttributeError, OSError, ValueError, RuntimeError):
    pass ## no usable stderr (e.g. Windows windowed build)

def parse_arguments() -> argparse.Namespace:
  parser = argparse.ArgumentParser(
    description='Lurkiti - Monitor livestreams from system tray'
  )
  parser.add_argument(
    '-V', '--version',
    action='version',
    version=f'%(prog)s {__version__}'
  )
  parser.add_argument(
    '-c', '--config',
    type=Path,
    help='Path to custom configuration file'
  )
  parser.add_argument(
    '-l', '--log-level',
    default='INFO',
    choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
    help='Set logging verbosity level'
  )
  parser.add_argument(
    '--denoise-logging',
    action='store_true',
    help='Reduce logging noise from dependencies'
  )
  return parser.parse_args()

def main() -> int:
  args = parse_arguments()
  setup_logging(args)
  enable_faulthandler()
  threading.excepthook = thread_excepthook
  app = QApplication([])
  app.setApplicationName('Lurkiti')
  app.setWindowIcon(QIcon(str(Path(__file__).parent / 'resources' / 'icons' / 'app-icon.png')))
  try:
    app.setDesktopFileName('lurkiti.desktop')
  except Exception:
    pass ## Older Qt bindings or platforms may not support this; ignore safely.
  app.setQuitOnLastWindowClosed(False)
  configure_child_reaping() ## after QApplication so Qt doesn't override our SIGCHLD disposition
  sys.excepthook = excepthook ## uses QMessageBox so must be set after QApplication
  load_sl_user_stuff()  ## also requires QApplication
  tray_icon = TrayIcon(app, args.config)
  tray_icon.show()
  return app.exec()


if __name__ == '__main__':
  sys.exit(main())
