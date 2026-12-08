"""Install and instantiate the public OCR readers in the external data directory."""
import hashlib
import importlib.metadata
import json
from pathlib import Path
import subprocess

from .data_paths import data_dir
from .readers.ocr import comparison_engine
from .readers.ocr.ndlocr_lite import runtime

KOTEN = '39e076f3807840e44256eb8d0796301192a15b73'
HONKOKU = '739498034f5c8b8e9adf6d39e712ad5e89483442'
PADDLE = 'PP-OCRv6_medium_det'


def install():
    from huggingface_hub import snapshot_download
    from .install_ocr import install as install_ndl, readiness
    base = data_dir()
    base.mkdir(parents=True,exist_ok=True)
    folder = base / 'ndlkotenocr-lite'
    if not folder.exists():
        subprocess.run(['git','clone','https://github.com/ndl-lab/ndlkotenocr-lite.git',str(folder)],check=True)
        subprocess.run(['git','-C',str(folder),'checkout','--detach',KOTEN],check=True)
    if subprocess.check_output(['git','-C',str(folder),'rev-parse','HEAD'],text=True).strip() != KOTEN:
        raise ValueError('Koten checkout is not the pinned revision')
    if readiness()['state'] != 'ready':
        install_ndl()
    (base/'honkoku-model.json').write_text(json.dumps({'folder': snapshot_download(
        'yuta1984/honkoku-ocr',revision=HONKOKU,cache_dir=base/'models',
        allow_patterns=['tokenizer.json','onnx/*.int8.onnx','README.md','LICENSE*'])}))
    paddle()
    print('Koshirai library readers installed.')


def readers(base):
    runtime({})
    ndl = next(iter(sorted((base/'ndlocr/environment/lib').glob('python*/site-packages/model/deim-*.onnx'))), None)
    if ndl is None:
        raise ValueError('NDLOCR-Lite model directory unavailable. Run sh setup.sh --install-library')
    honkoku = json.loads((base/'honkoku-model.json').read_text())['folder']
    engine=comparison_engine({'honkoku_package':honkoku, 'koten_package':str(base/'ndlkotenocr-lite/src'),
                              'ndl_package':str(ndl.parent.parent)})
    # The receipt needs model names and hashes. Keep installation paths private.
    pin = dict(engine.producer)
    pin['files'] = {str(Path(k).parent.name+'/'+Path(k).name)+':'+v[:12]:v for k,v in pin['files'].items()}
    return engine.read, pin


def paddle():
    from paddleocr import TextDetection
    import cv2
    import numpy as np
    detector=TextDetection(model_name=PADDLE,device='cpu',cpu_threads=2,enable_mkldnn=False)
    def detect(image):
        for result in detector.predict(cv2.cvtColor(np.asarray(image),cv2.COLOR_RGB2BGR)):
            for polygon in result['dt_polys']:
                poly=np.asarray(polygon,dtype=np.float32)
                x,y,w,h=cv2.boundingRect(poly)
                yield {'bbox':[max(x,0),max(y,0),min(image.width,x+w),min(image.height,y+h)],
                       'polygon':poly.tolist()}
    models=Path.home()/'.paddlex/official_models'/PADDLE
    fingerprint={}
    for f in sorted(models.glob('inference.*')):
        with f.open('rb') as stream:
            fingerprint[f.name]=hashlib.file_digest(stream,'sha256').hexdigest()
    if not fingerprint:raise ValueError('Paddle detector files cannot be fingerprinted')
    return detect,{'name':PADDLE, 'paddleocr':importlib.metadata.version('paddleocr'), 'files':fingerprint}


if __name__ == '__main__':
    install()
