"""Exercise the real git update path with disposable repos and fake hardware."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import uuid

import pytest

import wifi_helper

ROOT = Path(__file__).resolve().parents[1]


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_audio_detects_usb_and_honors_legacy_index(tmp_path):
    audio = script('audio-device')
    for index, name in enumerate(['HDMI', 'USB', 'Headset']):
        card = tmp_path / f'card{index}'
        (card / 'pcm0c').mkdir(parents=True)
        (card / 'id').write_text(name)
    (tmp_path / 'card1/usbid').touch()
    assert audio.detect(tmp_path, '') == 'USB'
    (tmp_path / 'card2/usbid').touch()
    with pytest.raises(ValueError):
        audio.detect(tmp_path, '')
    assert audio.detect(tmp_path, '2') == 'Headset'
    assert audio.detect(tmp_path, 'USB') == 'USB'


@pytest.mark.parametrize('args', [
    ['install', '-m', '600', '/dev/stdin', '/tmp/arbitrary-file'],
    ['profile', '../bad'],
    ['nmcli', 'connection', 'delete', 'uuid', 'any'],
    ['nmcli', 'networking', 'off'],
    ['iw', 'dev', 'wlan0', 'del'],
])
def test_helper_denies_unexpected_operations(args):
    with pytest.raises(ValueError):
        wifi_helper.command(args, None)


def test_profile_input_is_data(tmp_path, monkeypatch):
    monkeypatch.setattr(wifi_helper, 'MEMORY_PROFILES', tmp_path)
    uid = str(uuid.uuid4())
    with pytest.raises(ValueError):
        wifi_helper.command(['profile', uid], json.dumps(['a\n[ipv4]', '', False, None]))
    args = wifi_helper.command(['profile', uid], json.dumps(['Cafe', 'test-password', False, 'wpa-psk']))
    assert args == ['/usr/bin/nmcli', 'connection', 'load', str(tmp_path / f'{uid}.nmconnection')]
    assert 'psk=test-password' in Path(args[-1]).read_text()


@pytest.fixture
def release(tmp_path, monkeypatch):
    update = script('update')
    remote = tmp_path / 'upstream'
    install = tmp_path / 'pi'
    monkeypatch.delenv('AUTO_UPDATE', raising=False)
    monkeypatch.delenv('UPDATE_BRANCH', raising=False)

    def git(*args):
        subprocess.run(['git', '-C', remote, *args], check=True)

    remote.mkdir()
    git('init', '-b', 'main')
    git('config', 'user.email', 'test@example.org')
    git('config', 'user.name', 'Test')
    git('config', 'commit.gpgsign', 'false')
    (remote / '.gitignore').write_text('.runtime/\nclips/\n.env\n')
    (remote / 'version').write_text('old')
    git('add', '.')
    git('commit', '-m', 'old')
    git('clone', '.', str(install))
    (remote / 'version').write_text('new')
    git('commit', '-am', 'new')
    monkeypatch.chdir(install)
    update.RUNTIME.mkdir()
    update.CURRENT.symlink_to('original')
    Path('.env').write_text('existing')
    Path('clips').mkdir()
    Path('clips/clip.mp4').write_bytes(b'saved')
    real_run = update.run
    commands = []

    def run(*args, **kwargs):
        commands.append(args)
        if args[0] == 'systemctl':
            return ''
        if args[0] == 'scripts/environment.sh':
            assert (Path(args[1]) / 'version').read_text() == 'new'
            return '.runtime/candidate'
        return real_run(*args, **kwargs)

    monkeypatch.setattr(update, 'run', run)
    monkeypatch.setattr(update, 'healthy', lambda **kwargs: True)
    yield update, commands
    assert Path('.env').read_text() == 'existing'
    assert Path('clips/clip.mp4').read_bytes() == b'saved'
    assert not update.PENDING.exists()


def test_fast_forward_and_no_repeat_install(release):
    update, commands = release
    update.update()
    assert os.readlink(update.CURRENT) == 'candidate'
    assert Path('version').read_text() == 'new'
    commands.clear()
    update.update()
    assert not any(c[0] in ('systemctl', 'scripts/environment.sh') for c in commands)


def test_update_branch_is_followed_instead_of_main(release, monkeypatch):
    update, _ = release
    # Only dev has the new commit, so following main would find nothing.
    update.run('git', '-C', '../upstream', 'checkout', '-b', 'dev')
    update.run('git', '-C', '../upstream', 'branch', '-f', 'main', 'HEAD~1')
    update.run('git', 'checkout', '-b', 'dev')
    monkeypatch.setenv('UPDATE_BRANCH', 'dev')
    update.update()
    assert Path('version').read_text() == 'new'
    assert update.run('git', 'branch', '--show-current') == 'dev'


@pytest.mark.parametrize('checked_out, configured, message', [
    ('main', 'dev', 'On main, not dev'),
    ('dev', '', 'On dev, not main'),
])
def test_other_branch_is_left_alone(release, monkeypatch, checked_out, configured, message):
    update, commands = release
    update.run('git', 'checkout', '-B', checked_out)
    monkeypatch.setenv('UPDATE_BRANCH', configured)
    update.update()
    assert (update.RUNTIME / 'status').read_text().startswith(message)
    assert Path('version').read_text() == 'old'
    assert not any(c[0] == 'systemctl' for c in commands)


def test_missing_update_branch_preserves_install(release, monkeypatch):
    update, commands = release
    update.run('git', 'checkout', '-b', 'deleted')
    monkeypatch.setenv('UPDATE_BRANCH', 'deleted')
    update.update()
    assert 'Could not reach origin/deleted' in (update.RUNTIME / 'status').read_text()
    assert not any(c[0] == 'systemctl' for c in commands)


def test_startup_failure_rolls_back_code_and_dependencies(release, monkeypatch):
    update, commands = release
    monkeypatch.setattr(update, 'healthy', lambda **kwargs: Path('version').read_text() == 'old')
    monkeypatch.setattr(update.time, 'sleep', lambda _: None)
    with pytest.raises(RuntimeError, match='healthy'):
        update.update()
    assert os.readlink(update.CURRENT) == 'original'
    assert Path('version').read_text() == 'old'
    assert (update.RUNTIME / 'status').read_text().startswith('Rolled back')


def test_recording_defers_update(release, monkeypatch):
    update, commands = release
    monkeypatch.setattr(update, 'healthy', lambda **kwargs: False)
    update.update()
    assert not any(c[0] == 'systemctl' for c in commands)
    assert Path('version').read_text() == 'old'


def test_offline_preserves_install(release):
    update, commands = release
    update.run('git', 'remote', 'set-url', 'origin', '../offline')
    update.update()
    assert 'Could not reach' in (update.RUNTIME / 'status').read_text()
    assert not any(c[0] == 'systemctl' for c in commands)


def test_status_reports_only_revision_and_update_message(tmp_path, monkeypatch):
    import web_server

    monkeypatch.setattr(web_server, 'BASE_PATH', tmp_path)
    monkeypatch.setattr(web_server, 'VERSION', '123abcd')
    (tmp_path / '.runtime').mkdir()
    (tmp_path / '.runtime/status').write_text('Up to date')
    assert web_server.app.test_client().get("/api/bot/version").json == {'commit': '123abcd', 'status': 'Up to date'}
