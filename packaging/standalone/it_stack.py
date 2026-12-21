"""Render the registry release for isolated CI without building any images."""
import argparse
import json
import runpy
import sys

import yaml

from bundle import ENCODER
from stack import ROOT, REGISTRY, read_digests, registry_stack


def render(digests):
    dimensions = 384
    doc = registry_stack(ENCODER, dimensions, digests)
    services = doc['services']
    deploy = runpy.run_path(str(ROOT / 'scripts/deploy-memory.py'))
    name = deploy['STUB_SERVICE']
    stub = yaml.safe_load(deploy['embed_stub_services']('kairos-it'))[name]
    stub.pop('pull_policy')
    stub['image'] = services['memory-api']['image']
    stub['networks'] = ['inference']
    stub['entrypoint'][-1] = str(dimensions)
    services[name] = stub
    del services['inference']
    for role in ('memory-api', 'memory-worker'):
        service = services[role]
        service['depends_on'][name] = service['depends_on'].pop('inference')
        service['environment']['MEMORY_OLLAMA_URL'] = f"http://{name}:{deploy['STUB_PORT']}"
    # Strip the tag as well. Compose receives only registry@sha256 references.
    for service in services.values():
        digest = service['image'].split('@')[1]
        if digest not in digests.values():
            raise ValueError('unpublished image')
        service['image'] = f'{REGISTRY}@{digest}'
    return doc


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--embed-stub', action='store_true', required=True)
    parser.parse_args()
    print(json.dumps(render(read_digests(sys.stdin.read()))))
