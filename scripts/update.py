"""Fast-forward a clean installation. Keep the previous commit and venv together."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

RUNTIME = Path('.runtime')
PENDING = RUNTIME / 'pending.json'
CURRENT = RUNTIME / 'current'


def run(*args, timeout=60):
    return subprocess.check_output(args, text=True, timeout=timeout).strip()


def status(message):
    print(message, flush=True)
    tmp = RUNTIME / 'status.tmp'
    tmp.write_text(message)
    tmp.replace(RUNTIME / 'status')


def select_env(target):
    tmp = RUNTIME / 'next'
    tmp.unlink(missing_ok=True)
    tmp.symlink_to(target)
    tmp.replace(CURRENT)


def healthy(require_idle=False):
    try:
        with urlopen('http://127.0.0.1:8080/api/bot/status', timeout=2) as response:
            state = json.load(response)['state']
            return state == 'IDLE' or (not require_idle and state in ('RECORDING', 'SAVING'))
    except (OSError, ValueError, KeyError):
        return False


def start():
    run('systemctl', '--user', 'daemon-reload')
    run('systemctl', '--user', 'restart', 'highlight-bot.service')
    for _ in range(30):
        if healthy():
            return
        time.sleep(1)
    raise RuntimeError('Bot did not become healthy')


def rollback():
    old, new, env = json.loads(PENDING.read_text())
    if run('git', 'rev-parse', 'HEAD') not in (old, new):
        raise RuntimeError('Checkout changed during update. Manual recovery required.')
    run('systemctl', '--user', 'stop', 'highlight-bot.service')
    run('git', 'reset', '--keep', old)
    select_env(env)
    start()
    PENDING.unlink()
    status('Rolled back failed update ' + new[:7])


def update():
    if PENDING.exists():
        if healthy() and not healthy(require_idle=True):
            return status('Recovery deferred while recording')
        rollback()
        return
    if os.getenv('AUTO_UPDATE') == '0':
        return status('Automatic updates disabled')
    branch = os.getenv('UPDATE_BRANCH') or 'main'
    # Never switch branches here. Rollback can only move the branch that is checked out.
    checked_out = run('git', 'branch', '--show-current') or 'a detached commit'
    if checked_out != branch:
        return status(f'On {checked_out}, not {branch} · update skipped')
    if run('git', 'status', '--porcelain'):
        return status('Local changes · update skipped')
    old = run('git', 'rev-parse', 'HEAD')
    status('Checking for updates')
    try:
        run('git', 'fetch', '--no-tags', 'origin', 'refs/heads/' + branch, timeout=30)
    except (subprocess.SubprocessError, OSError):
        return status(f'Could not reach origin/{branch} · running installed version')
    new = run('git', 'rev-parse', 'FETCH_HEAD')
    if new == old:
        return status('Up to date')
    if subprocess.run(['git', 'merge-base', '--is-ancestor', new, old]).returncode == 0:
        return status('Local build ahead of origin')
    run('git', 'merge-base', '--is-ancestor', old, new)
    # Never silently change root-owned files or system dependencies.
    if run('git', 'diff', '--name-only', old, new, '--', 'src/wifi_helper.py',
           'scripts/environment.sh', 'scripts/packages.sh', 'scripts/build-audio.sh', 'setup.sh', 'systemd'):
        return status('Installer changed · run git pull --ff-only and ./setup.sh')
    if not healthy(require_idle=True):
        return status('Update deferred until idle')
    status('Validating ' + new[:7])
    # Build dependencies while the installed bot is still available.
    with tempfile.TemporaryDirectory(dir=RUNTIME) as staging:
        run('git', 'worktree', 'add', '--detach', staging, new)
        try:
            env = run('scripts/environment.sh', staging, timeout=480)
        finally:
            run('git', 'worktree', 'remove', '--force', staging)
    if run('git', 'status', '--porcelain') or run('git', 'rev-parse', 'HEAD') != old:
        return status('Checkout changed · update skipped')
    if not healthy(require_idle=True):
        return status('Update deferred until idle')
    status('Installing ' + new[:7])
    # A power loss after this point is recovered on the next timer run.
    tmp = PENDING.with_suffix('.tmp')
    tmp.write_text(json.dumps([old, new, os.readlink(CURRENT)]))
    tmp.replace(PENDING)
    try:
        run('systemctl', '--user', 'stop', 'highlight-bot.service')
        run('git', 'merge', '--ff-only', new)
        select_env(os.path.relpath(env, RUNTIME))
        start()
    except Exception:
        rollback()
        raise
    PENDING.unlink()
    status('Updated successfully')


if __name__ == '__main__':
    with (RUNTIME / 'setup.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            update()
        except Exception:
            if PENDING.exists():
                status('Recovery failed · check update logs')
            elif not (RUNTIME / 'status').read_text().startswith('Rolled back'):
                status('Update failed · check update logs')
            raise
