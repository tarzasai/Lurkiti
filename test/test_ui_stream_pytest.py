import json
from pathlib import Path
from unittest.mock import patch

import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def write_tmp_config(tmp_path):
    cfgf = tmp_path / 'cfg.json'
    cfgf.write_text(json.dumps({
        'streams': {}, 'check_interval_mins': 60, 'autostart_monitoring': False,
        'windows': {'settings_window': {'x':100,'y':100,'width':700,'height':600}}
    }))
    return cfgf


def test_stream_preview_updates(app, tmp_path, mock_sls):
    from lurkiti.model import Configuration
    from lurkiti.ui.stream import StreamDialog

    class _FakePlugin:
        def __init__(self, session, url):
            pass
        def get_metadata(self):
            return {'author': 'Test'}

    cfg_path = write_tmp_config(tmp_path)
    cfg = Configuration(Path(cfg_path))
    # patch sls.resolve_url so dialog creation and updates won't call real Streamlink
    with mock_sls(resolve_return=('youtube', _FakePlugin, 'https://example.com/video')), \
         patch('lurkiti.ui.stream.get_stream_icon', return_value=None):
        # create dialog and fill fields while patched
        dlg = StreamDialog(None, cfg)
        dlg.text_url.setText('https://example.com/video')
    # set some fields and update preview
    dlg.text_name.setText('Test')
    dlg.text_quality.setText('best')
    dlg.text_player.setText('mpv')
    dlg.text_sl_args.setPlainText('--opt val')
    dlg._update_preview()
    preview = dlg.text_preview.toPlainText()
    assert 'streamlink' in preview
    assert 'https://example.com/video' in preview
from lurkiti.model import Stream


def test_stream_dialog_load_and_get_stream(qtbot):
    # Create a Stream instance to edit
    s = Stream(url='https://py.example/', name='Py', type='py', quality='best', notify=True)
    # Create a minimal Configuration object backed by a temp file
    import tempfile, json
    from pathlib import Path
    tmp = tempfile.NamedTemporaryFile('w+', delete=False)
    json.dump({'streams': {}, 'check_interval_mins': 1, 'autostart_monitoring': False}, tmp)
    tmp.flush(); tmp.close()
    from lurkiti.model import Configuration
    from lurkiti.ui.stream import StreamDialog
    cfg = Configuration(Path(tmp.name))
    dlg = StreamDialog(None, cfg, stream=s)
    qtbot.addWidget(dlg)
    dlg.show()
    # Ensure fields are populated
    assert dlg.text_url.text() == s.url
    assert dlg.text_name.text() == s.name
    # Simulate user changing name
    dlg.text_name.setText('PyChanged')
    # Accept the dialog and read back stream
    from PyQt6.QtWidgets import QDialogButtonBox
    ok_btn = dlg.buttonBox.button(QDialogButtonBox.StandardButton.Ok)
    from PyQt6.QtCore import Qt
    qtbot.mouseClick(ok_btn, Qt.MouseButton.LeftButton)
    new_s = dlg.get_stream()
    assert new_s.name == 'PyChanged'


@pytest.mark.parametrize('default_notify', [False, True])
def test_title_filter_enabled_only_when_stream_notifies(qtbot, tmp_path, default_notify):
    from lurkiti.model import Configuration, NotifyMode
    from lurkiti.ui.stream import StreamDialog

    cfg = Configuration(Path(write_tmp_config(tmp_path)))
    cfg.default_notify = default_notify
    s = Stream(url='https://py.example/', name='Py', type='py', notify=NotifyMode.DEFAULT)
    dlg = StreamDialog(None, cfg, stream=s)
    qtbot.addWidget(dlg)

    assert dlg.text_title_filter.isEnabled() is default_notify
    dlg.radio_notify[NotifyMode.NO].setChecked(True)
    assert not dlg.text_title_filter.isEnabled()
    dlg.radio_notify[NotifyMode.PERSISTENT].setChecked(True)
    assert dlg.text_title_filter.isEnabled()
    dlg.check_always_on.setChecked(True)
    assert not dlg.text_title_filter.isEnabled()
    dlg.check_always_on.setChecked(False)
    dlg.radio_notify[NotifyMode.YES].setChecked(True)
    assert dlg.text_title_filter.isEnabled()
