"""Build the offline Linux/amd64 distribution. Run from a clean Kairos checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile

import yaml
from stack import ROOT, VERSION, TAGS, nginx, read_digests, registry_stack, stack

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

HERE = Path(__file__).resolve().parent
CACHE = ROOT/'.cache/kairos-models'
OUTPUT = ROOT/'.cache'/('kairos-'+VERSION+'-linux-amd64')
ENCODER = 'multilingual-e5-small'
BASE_URL = 'https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/'
WEIGHTS = {
    'e5.onnx': ('onnx/model_quantized.onnx','f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193'),
    'e5-tokenizer.json': ('tokenizer.json','0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39'),
}


GUIDES = ('README.es.md','NOTICE.md','NOTICE.es.md','EMBEDDINGS.md','EMBEDDINGS.es.md')  # English and Spanish
BACKUP = ('kairos-backup.sh','kairos-backup.ps1')  # copy and restore the package, on Linux or macOS and on Windows


def checksum(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def weights():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, (source, expected) in WEIGHTS.items():
        dest = CACHE/name
        if not dest.exists():
            part = CACHE/(name+'.partial')
            with urllib.request.urlopen(BASE_URL+source, timeout=180) as stream, part.open('wb') as out:
                shutil.copyfileobj(stream, out)
            if checksum(part) != expected:
                raise RuntimeError('Unexpected SHA-256 for '+source)
            part.replace(dest)
        if checksum(dest) != expected:
            raise RuntimeError('Unexpected SHA-256 for '+name)


def run(*args, **kwargs):
    return subprocess.run(['docker', *map(str,args)], cwd=ROOT, check=True, **kwargs)


def build(role):
    tag = TAGS[role]
    if role == 'postgres':
        run('build','--target','postgres-pgvector','-f','server/memory_platform/Dockerfile','-t',tag,'.')
    elif role == 'mcp':
        run('build','-t',tag,'mcp')
    elif role == 'inference':
        weights()
        # Keep unrelated model files and synced-folder metadata out of the build.
        with tempfile.TemporaryDirectory() as context:
            for name in WEIGHTS:
                shutil.copyfile(CACHE/name, Path(context)/name)
            for name in ('inference.py', 'Dockerfile.inference', 'requirements-inference.txt'):
                shutil.copyfile(HERE/name, Path(context)/name)
            run('build','--build-arg','BASE='+TAGS['api'],
                '-f', Path(context)/'Dockerfile.inference','-t',tag,context)
    else:
        with tempfile.TemporaryDirectory(dir=OUTPUT) as context:
            if role == 'api':
                dockerfile = (ROOT/'server/memory_platform/Dockerfile').read_bytes() + (
                    b'\nFROM api AS standalone\nCOPY --chmod=0644 packaging/standalone/first_run.py /app/first_run.py\n')
                args = []
            else:
                dockerfile = (ROOT/'web/Dockerfile').read_bytes() + (
                    b'\nFROM final AS standalone\nCOPY --chown=101:101 packaging/standalone/setup /usr/share/nginx/html/setup\n'
                    b'COPY --from=overlay --chmod=0644 nginx.conf /etc/nginx/nginx.conf\n')
                (Path(context)/'nginx.conf').write_bytes(nginx().encode())
                args = ['--build-context','overlay='+context]
            run('build','--target','standalone','-f','-',*args,'-t',tag,'.',input=dockerfile)


def write_stack(registry=False, digests=None):
    # newline='\n' everywhere: the release files are read on Linux (`sha256sum -c` takes a CR for part of the file name), whatever host builds them.
    OUTPUT.mkdir(parents=True, exist_ok=True)
    doc = registry_stack(ENCODER,384,read_digests(digests.read_text(encoding='utf-8'))) if registry else stack(ENCODER,384)
    compose = OUTPUT/('kairos-compose.yaml' if registry else 'compose.yaml')
    compose.write_text(yaml.safe_dump(doc, sort_keys=False, width=170), encoding='utf-8', newline='\n')
    if registry:
        # The release attaches it next to the Compose file: `sha256sum -c kairos-compose.yaml.sha256` (README).
        (OUTPUT/'kairos-compose.yaml.sha256').write_text(f'{checksum(compose)}  kairos-compose.yaml\n', encoding='utf-8', newline='\n')
        (OUTPUT/'kairos-backup.sha256').write_text(''.join(f'{checksum(HERE/name)}  {name}\n' for name in BACKUP), encoding='utf-8', newline='\n')
    for file in ('README.md','variables.env',*GUIDES,*BACKUP):
        shutil.copyfile(HERE/file,OUTPUT/file)
    shutil.copyfile(ROOT/'LICENSE',OUTPUT/'LICENSE')
    run('compose','--env-file',OUTPUT/'variables.env','-p','kairos-package-check','-f',compose,'config','--quiet')


def export():
    images = OUTPUT/'images.tar'
    details = json.loads(run('image','inspect',*TAGS.values(),stdout=subprocess.PIPE).stdout)
    if any((image['Os'],image['Architecture']) != ('linux','amd64') for image in details):
        raise SystemExit('Build on Linux/amd64 or Docker Desktop with Linux/amd64 containers')
    run('image','save','-o',images,*TAGS.values())
    manifest = {tag:image['Id'] for tag,image in zip(TAGS.values(),details,strict=True)}
    (OUTPUT/'images.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8',newline='\n')
    files = ['compose.yaml','variables.env','README.md','LICENSE',*GUIDES,*BACKUP,'images.tar','images.json']
    (OUTPUT/'SHA256SUMS').write_text(''.join(f'{checksum(OUTPUT/path)}  {path}\n' for path in files),encoding='utf-8',newline='\n')
    target = OUTPUT.parent/(OUTPUT.name+'.zip')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=2) as archive:
        for name in [*files, 'SHA256SUMS']:
            archive.write(OUTPUT/name, name)
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('ZIP failed verification')
    print(checksum(target),target,flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',choices=['all','stack','registry','export',*TAGS],default='all')
    parser.add_argument('--digests',type=Path,help='registry: the digests recorded by the image workflow (one image@sha256 per line)')
    options = parser.parse_args(argv)
    action = options.action
    if action == 'registry' and not options.digests:
        parser.error('registry needs --digests: the Compose file of a release pins every image to its digest')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if action in ('stack','registry','export','all'):
        write_stack(registry=action == 'registry', digests=options.digests)
    if action == 'all':
        for name in TAGS:
            build(name)
    if action in TAGS:
        build(action)
    if action in ('export','all'):
        export()


if __name__ == '__main__':
    main()
