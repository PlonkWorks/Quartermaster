"""App-close handoff for the fixed cap owner. Never reboot or flash."""
import argparse
import json
import os
from pathlib import Path
import sys

# Executed with -I after the old app has released its devices. Only the fixed
# installed application can supply the client; no CLI path/root override exists.
APP = Path('/usr/share/APPLaunch/apps/quartermaster')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--activate', choices=('scout', 'lora'))
    actions.add_argument('--select', choices=('scout', 'lora'))
    actions.add_argument('--remember', choices=('scout', 'lora'))
    actions.add_argument('--restore', action='store_true')
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args(argv)
    if args.probe and not args.restore:
        return 2
    if Path(__file__).absolute() != APP / 'tools/cap_profile_client.py':
        return 2
    sys.path.insert(0, str(APP))
    from quartermaster.system import cap_profile_client as client, launcher
    if not client.context_ready():
        return 2
    # No Quartermaster argv remains in this process; the root owner independently
    # checks all surviving device owners before changing any boot bytes.
    action, target = ('restore', None) if args.restore else ('remember', args.remember) if args.remember else \
        ('activate', args.activate) if args.activate else ('select', args.select)
    result = client.invoke(target, action=action)
    if target is not None:
        result['requested_profile'] = target
    result['requested_action'] = action
    os.environ[client.NOTICE] = json.dumps(result)
    os.chdir(APP)
    with launcher.across_exec():
        os.execv(client.PYTHON, [client.PYTHON, '-B', '-m', 'quartermaster', '--no-splash',
                                *(['--probe'] if args.probe else [])])
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
