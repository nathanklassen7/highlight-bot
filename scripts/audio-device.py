"""Choose an ALSA card ID, independent of USB enumeration order."""
import os
from pathlib import Path
import sys


def detect(root, override):
    cards = [p for p in root.glob('card[0-9]*') if (p / 'pcm0c').is_dir()]
    if override:
        cards = [p for p in cards if override in (p.name[4:], (p / 'id').read_text().strip())]
    else:
        cards = [p for p in cards if (p / 'usbid').exists()]
    if len(cards) != 1:
        raise ValueError(f'Found {len(cards)} matching capture cards. Check arecord -l '
                         'and set SOUND_CARD_INDEX in .env.')
    return (cards[0] / 'id').read_text().strip()


if __name__ == '__main__':
    try:
        print(detect(Path('/proc/asound'), os.getenv('SOUND_CARD_INDEX')))
    except ValueError as e:
        sys.exit(str(e))
