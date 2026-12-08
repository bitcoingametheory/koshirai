"""Stage a page on Android and import one official Miwo v2 export."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
from zipfile import ZipFile

from PIL import Image, ImageOps
import numpy as np


def _adb(serial, *args):
    return subprocess.run(['adb', '-s', serial, *args], check=True, capture_output=True, timeout=90)


def stage(serial, source):
    """Use the normal image picker with an already configured Android device."""
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image).convert('RGB')
        with io.BytesIO() as stream:
            image.save(stream, 'PNG')
            payload = stream.getvalue()
    from tempfile import TemporaryDirectory
    name = 'page-' + hashlib.sha256(payload).hexdigest()[:20] + '.png'
    remote = '/sdcard/Pictures/Koshirai/' + name
    _adb(serial, 'shell', 'mkdir', '-p', '/sdcard/Pictures/Koshirai')
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(payload)
        _adb(serial, 'push', str(path), remote)
    _adb(serial, 'shell', 'am', 'broadcast', '-a', 'android.intent.action.MEDIA_SCANNER_SCAN_FILE', '-d', 'file://' + remote)
    return {'android_image': remote}


def pull(serial, name, destination):
    if not re.fullmatch(r'[A-Za-z0-9_. ()-]+\.zip', name, re.IGNORECASE) or name.startswith('.'):
        raise ValueError('Use the exact ZIP filename in Android Downloads')
    if destination.exists():
        raise FileExistsError(destination)
    _adb(serial, 'pull', '/sdcard/Download/' + name, str(destination))
    return {'zip': str(destination)}


def _pixels(image):
    return np.asarray(ImageOps.exif_transpose(image).convert('L').resize((96, 96)), dtype=float)


def read_export(archive, image):
    """Bind one export to the precise page image. Coordinates remain Miwo-native."""
    with ZipFile(archive) as package:
        members = package.infolist()
        if len(members) > 32 or sum(i.file_size for i in members) > 80_000_000:
            raise ValueError('Expected a bounded single-page Miwo export')
        images = [i for i in members if PurePosixPath(i.filename).name == 'image.jpg']
        ruri = [i for i in members if PurePosixPath(i.filename).name == 'ruri.json']
        if len(images) != 1 or len(ruri) != 1 or PurePosixPath(ruri[0].filename).parent != PurePosixPath(images[0].filename).parent:
            raise ValueError('Export a single page with its image and character data')
        with Image.open(io.BytesIO(package.read(images[0]))) as original:
            width, height = original.size
            x = _pixels(original)
        y = _pixels(image)
        if (abs(width / height - image.width / image.height) > .025 or
            min(x.std(), y.std()) < 10 or np.corrcoef(x.ravel(), y.ravel())[0, 1] < .985
            or np.abs(x-y).mean() > 12):
            raise ValueError('Miwo export photograph does not match the supplied page')
        rows = json.loads(package.read(ruri[0]))
    if not isinstance(rows, list):
        raise ValueError('Unsupported Miwo character format')
    chars = []
    for index,row in enumerate(rows):
        x,y,w,h = (row[key] for key in ('x', 'y', 'w', 'h'))
        text=row['char']
        if (row['index']!=index or not isinstance(text,str) or len(text)!=1
            or not (0<=x<width and 0<=y<height and 0<w<=width and 0<h<=height)):
            raise ValueError('Invalid Miwo character center, size or index')
        chars.append({'text':text,'line':row['line'],'index':index,'center':[x,y],'size':[w,h]})
    return {'schema': 'miwo-v2-page-export-v1', 'archive_sha256': hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
            'dimensions': [width,height], 'characters': chars}


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    send = sub.add_parser('stage', help='Push one page to a device or emulator photo folder')
    receive = sub.add_parser('pull', help='Pull a locally saved export from Android Downloads')
    for command in (send, receive):
        command.add_argument('--serial', required=True, help='Device from adb devices')
    send.add_argument('image', type=Path)
    receive.add_argument('zip_name')
    receive.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    result = stage(args.serial,args.image) if args.action=='stage' else pull(args.serial,args.zip_name,args.output)
    print(json.dumps(result, ensure_ascii=False))
    return 0
