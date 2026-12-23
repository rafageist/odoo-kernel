"""Minimal Chrome DevTools Protocol driver (real Chromium, no Odoo test mode).

Used to check that the bare kernel web client boots and renders in a real browser exactly as in
production: HttpCase would switch Odoo to test mode, which loads the web.assets_tests bundle.
"""
import contextlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests


class Chrome:
    def __init__(self, binary):
        self.binary, self.errors, self._id = binary, [], 0

    def __enter__(self):
        import websocket  # websocket-client
        self.profile = tempfile.mkdtemp(prefix='kernel-chrome-')
        self.proc = subprocess.Popen(
            [self.binary, '--headless', '--remote-debugging-port=0', '--remote-allow-origins=*',
             f'--user-data-dir={self.profile}', '--no-first-run', '--no-default-browser-check', '--no-sandbox',
             '--disable-gpu', '--disable-dev-shm-usage', '--disable-extensions', '--window-size=1366,768',
             'about:blank'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.profile) / 'DevToolsActivePort'
        for _ in range(100):
            if port_file.exists() and port_file.read_text().strip():
                break
            time.sleep(0.2)
        port = int(port_file.read_text().split()[0])
        targets = requests.get(f'http://127.0.0.1:{port}/json/list', timeout=10).json()
        page = next(t for t in targets if t['type'] == 'page')
        self.ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=30, suppress_origin=True)
        for domain in ('Page', 'Runtime', 'Log', 'Network'):
            self.send(f'{domain}.enable')
        return self

    def __exit__(self, *exc):
        with contextlib.suppress(Exception):
            self.ws.close()
        self.proc.terminate()
        with contextlib.suppress(subprocess.TimeoutExpired):
            self.proc.wait(10)
        if self.proc.poll() is None:
            self.proc.kill()
        shutil.rmtree(self.profile, ignore_errors=True)

    def _event(self, msg):
        method, p = msg.get('method'), msg.get('params', {})
        if method == 'Runtime.exceptionThrown':
            d = p['exceptionDetails']
            self.errors.append('exception: ' + (d.get('exception', {}).get('description') or d.get('text', '')))
        elif method == 'Runtime.consoleAPICalled' and p.get('type') == 'error':
            self.errors.append('console.error: ' + ' '.join(str(a.get('value', a.get('description', ''))) for a in p['args']))
        elif method == 'Log.entryAdded' and p['entry'].get('level') == 'error':
            self.errors.append(f"log: {p['entry'].get('text')} {p['entry'].get('url', '')}")

    def send(self, method, params=None):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get('id') == mid:
                if 'error' in msg:
                    raise RuntimeError(f'{method}: {msg["error"]}')
                return msg.get('result', {})
            self._event(msg)

    def evaluate(self, expr):
        res = self.send('Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True})
        return res.get('result', {}).get('value')

    def goto(self, url):
        self.send('Page.navigate', {'url': url})

    def wait(self, expr, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if self.evaluate(f'(() => {{ try {{ return !!({expr}); }} catch (e) {{ return false; }} }})()'):
                return
            time.sleep(0.25)
        raise TimeoutError(f'timeout waiting for {expr}; browser errors: {self.errors}')

    def set_cookie(self, url, name, value):
        self.send('Network.setCookie', {'url': url, 'name': name, 'value': value})
