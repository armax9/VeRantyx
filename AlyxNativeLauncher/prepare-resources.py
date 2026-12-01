#!/usr/bin/env python3
"""Fetch verified runtime resources, then apply the launcher sources in this folder."""
from pathlib import Path
import hashlib, shutil, ssl, subprocess, tempfile, urllib.request

ROOT = Path(__file__).resolve().parent
URL = 'https://github.com/armax9/VeRantyx/releases/download/alyx-native-launcher-v1.0.0/Alyx%20Native-1.0.0.zip'
SHA256 = 'fb1fb93929bf5a678ba96fb537275b77ecafc8b213cf98c71649e16b60092f32'
resources = ROOT / 'Resources'
if not (resources / 'package/runtime/python/bin/python3').is_file():
    with tempfile.TemporaryDirectory(prefix='alyx-launcher-resources-') as temporary:
        temporary = Path(temporary)
        archive = temporary / 'launcher.zip'
        print('Downloading the verified native runtime resources...')
        context = ssl.create_default_context(cafile='/etc/ssl/cert.pem')
        with urllib.request.urlopen(URL, context=context, timeout=120) as response, archive.open('wb') as output:
            shutil.copyfileobj(response, output)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
            raise SystemExit('Runtime archive checksum mismatch.')
        subprocess.run(['/usr/bin/ditto', '-x', '-k', '--norsrc', '--noextattr', str(archive), str(temporary)], check=True)
        shutil.copytree(temporary / 'Alyx Native.app/Contents/Resources', resources, symlinks=True, dirs_exist_ok=True)
(ROOT / 'Sources').mkdir(exist_ok=True)
for name in ('main.m', 'icon.m'):
    shutil.copy2(ROOT / name, ROOT / 'Sources' / name)
for name in ('backend.py', 'README.md'):
    shutil.copy2(ROOT / name, resources / name)
for name in ('install.py', 'start.command', 'prepare_native_ui.py', 'normalize_save_names.py'):
    shutil.copy2(ROOT / name, resources / 'package' / name)
print('Runtime resources ready.')
