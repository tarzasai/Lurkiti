import sys

import pytest

from lurkiti import __version__
from lurkiti.main import parse_arguments


@pytest.mark.parametrize('flag', ['-V', '--version'])
def test_version_option_prints_version(monkeypatch, capsys, flag):
  monkeypatch.setattr(sys, 'argv', ['lurkiti', flag])
  with pytest.raises(SystemExit) as exc:
    parse_arguments()
  assert exc.value.code == 0
  assert capsys.readouterr().out.strip() == f'lurkiti {__version__}'


def _raise_and_capture():
  try:
    raise ValueError('boom')
  except ValueError:
    return sys.exc_info()


def test_excepthook_reports_traceback_and_survives_dialog_failure(monkeypatch, capsys):
  from lurkiti import main
  def broken_dialog(*args):
    raise RuntimeError('no dialog')
  monkeypatch.setattr(main.QMessageBox, 'critical', broken_dialog)
  monkeypatch.setattr(main, 'syslog', None)
  main.excepthook(*_raise_and_capture())
  err = capsys.readouterr().err
  assert 'Uncaught exception ValueError' in err
  assert 'ValueError: boom' in err
  assert 'Failed to show the error dialog' in err
  assert 'RuntimeError: no dialog' in err


def test_report_crash_falls_back_to_syslog_when_stderr_fails(monkeypatch):
  from unittest.mock import MagicMock
  from lurkiti import main
  class BrokenStderr:
    def write(self, _):
      raise OSError('broken pipe')
  fake_syslog = MagicMock()
  monkeypatch.setattr(main, 'syslog', fake_syslog)
  monkeypatch.setattr(sys, 'stderr', BrokenStderr())
  main.report_crash('Uncaught exception ValueError', *_raise_and_capture())
  priority, text = fake_syslog.syslog.call_args.args
  assert priority == fake_syslog.LOG_CRIT
  assert 'ValueError: boom' in text


def test_report_crash_skips_syslog_when_stderr_is_the_journal(monkeypatch, tmp_path):
  import os
  from unittest.mock import MagicMock
  from lurkiti import main
  fake_syslog = MagicMock()
  monkeypatch.setattr(main, 'syslog', fake_syslog)
  with open(tmp_path / 'stderr', 'w') as stream:
    st = os.fstat(stream.fileno())
    monkeypatch.setenv('JOURNAL_STREAM', f'{st.st_dev}:{st.st_ino}')
    monkeypatch.setattr(sys, 'stderr', stream)
    main.report_crash('Uncaught exception ValueError', *_raise_and_capture())
  fake_syslog.syslog.assert_not_called()
  assert 'ValueError: boom' in (tmp_path / 'stderr').read_text()
