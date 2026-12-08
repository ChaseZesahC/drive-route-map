"""Screenshot a built route page at desktop width and inside a 390 px phone frame.

usage:
  python shot.py <dir containing index.html> [plan-id]

Writes <dir>/_shot_desktop.png and <dir>/_shot_phone.png; look at both before sharing the page.
Uses headless Chrome, Chromium or Edge (set CHROME=/path/to/browser if it is not found).
Chrome's own minimum window width is about 500 px, so the phone view loads the page in a 390 px iframe.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

CANDIDATES = [
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
    r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
]
NAMES = ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome', 'msedge',
         'microsoft-edge']


def find_browser():
    if os.environ.get('CHROME'):
        return os.environ['CHROME']
    for n in NAMES:
        p = shutil.which(n)
        if p:
            return p
    for p in CANDIDATES:
        if Path(p).exists():
            return p
    sys.exit('No Chrome/Chromium/Edge found; set CHROME=/path/to/browser')


def shoot(browser, url, out, size):
    subprocess.run([browser, '--headless=new', '--disable-gpu', '--hide-scrollbars',
                    '--allow-file-access-from-files', f'--window-size={size}', '--virtual-time-budget=8000',
                    f'--screenshot={out}', url],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    d = Path(sys.argv[1]).resolve()
    page = d / 'index.html'
    if not page.exists():
        sys.exit(f'{page} not found')
    frag = f'#plan-{sys.argv[2]}' if len(sys.argv) > 2 else ''
    browser = find_browser()
    phone = d / '_phone.html'
    phone.write_text('<!DOCTYPE html><html><body style="margin:0;background:#888">'
                     f'<iframe src="index.html{frag}" style="width:390px;height:1800px;border:0;background:#fff">'
                     '</iframe></body></html>', encoding='utf-8')
    shoot(browser, page.as_uri() + frag, d / '_shot_desktop.png', '1280,2600')
    shoot(browser, phone.as_uri(), d / '_shot_phone.png', '600,1800')
    phone.unlink()
    for f in ('_shot_desktop.png', '_shot_phone.png'):
        print(d / f)


if __name__ == '__main__':
    main()
