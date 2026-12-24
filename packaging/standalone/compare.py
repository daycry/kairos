"""CPU comparison on Kairos's public synthetic data only. Pure semantic ranking, not the hybrid gate."""
import argparse
import contextlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.request import Request, urlopen

os.environ.setdefault('NoDefaultCurrentDirectoryInExePath', '1')  # the programs this script starts are looked for only in the PATH

DATA = Path('server/memory_platform/tests/retrieval_eval')


def onnx(path):
    import numpy as np
    import onnxruntime as rt
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(path/'e5-tokenizer.json'))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=1, pad_token='<pad>')
    options = rt.SessionOptions()
    options.intra_op_num_threads = 2
    session = rt.InferenceSession(str(path/'e5.onnx'), options, providers=['CPUExecutionProvider'])

    def embed(texts):
        encoded = tokenizer.encode_batch(texts)
        mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
        arrays = {'input_ids': np.array([e.ids for e in encoded], dtype=np.int64),
                  'attention_mask': mask, 'token_type_ids': np.zeros_like(mask)}
        values = session.run(None, {i.name: arrays[i.name] for i in session.get_inputs()})[0]
        if values.ndim == 3:
            values = (values * mask[:, :, None]).sum(axis=1)/mask.sum(axis=1)[:, None]
        return values.tolist()
    return embed


@contextlib.contextmanager
def engine(model, path):
    if model == 'e5':
        yield onnx(path)
        return
    server = next((path/'cpu').rglob('llama-server.exe'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    with (path/(model + '.log')).open('wb') as log:
        proc = subprocess.Popen([str(server), '-m', str(path/(model+'.gguf')), '--host','127.0.0.1',
                                 '--port',str(port),'--embeddings','--pooling', 'mean' if model=='nomic' else 'last',
                                 '-t','2','-tb','2','-np','1','-c','2048','-b','2048','-ub','2048'],
                                stdout=log, stderr=log, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError(f'{model} failed to load')
                try:
                    with urlopen(url+'/health', timeout=2):
                        break
                except OSError:
                    time.sleep(.5)
            def embed(texts):
                body = json.dumps({'input': texts, 'encoding_format':'float'}).encode()
                with urlopen(Request(url+'/v1/embeddings',data=body,headers={'Content-Type':'application/json'}),timeout=120) as reply:
                    return [d['embedding'] for d in sorted(json.load(reply)['data'],key=lambda x:x['index'])]
            yield embed
        finally:
            proc.terminate()
            proc.wait(timeout=20)


def normalized(vector):
    norm = math.sqrt(sum(x*x for x in vector))
    if not norm or not math.isfinite(norm):
        raise ValueError('bad embedding')
    return [x/norm for x in vector]


def measure(model, path):
    records = [json.loads(l) for f in ('dataset-v1.jsonl','dataset-v1-negatives.jsonl')
               for l in (DATA/f).read_text(encoding='utf-8').splitlines() if l.strip()]
    docs = [d for d in records if d['type']!='question']
    questions = [d for d in records if d['type']=='question']
    doc_prefix, query_prefix = {
        'nomic': ('search_document: ', 'search_query: '), 'e5': ('passage: ', 'query: '),
        'qwen': ('', 'Instruct: Given a search query, retrieve relevant passages that answer the query\nQuery: '),
    }[model]
    rows = []
    for doc in docs:
        text = doc.get('title','')+'\n'+doc['content']
        for pos in range(0,len(text),640):
            rows.append((doc['id'],doc_prefix+text[pos:pos+750]))
            if pos+750 >= len(text):
                break
    print(model, len(docs),len(rows),len(questions),flush=True)
    with engine(model,path) as embed:
        embed([query_prefix+'Kairos'])
        start=time.perf_counter()
        vectors=[]
        for i in range(0,len(rows),4):
            chunk=rows[i:i+4]
            batch=embed([s for _,s in chunk])
            assert len(batch)==len(chunk)
            vectors.extend(normalized(v) for v in batch)
        index_elapsed=time.perf_counter()-start
        hits=[]; negative=[]; elapsed=[]
        for q in questions:
            start=time.perf_counter()
            vec=normalized(embed([query_prefix+q['q']])[0])
            elapsed.append(1000*(time.perf_counter()-start))
            scores={}
            for (key,_),v in zip(rows,vectors,strict=True):
                score=sum(x*y for x,y in zip(vec,v,strict=True))
                scores[key]=max(score,scores.get(key,-2))
            if not q['expected']:
                negative.append(max(scores.values()))
                continue
            ranked=sorted(scores,key=scores.get,reverse=True)
            rank=min(ranked.index(item)+1 for item in q['expected'])
            hits.append((q['subset'],rank,max(scores.values())))
    assert len(hits)==72 and len(negative)==24
    stats={'model':model,'dimensions':len(vectors[0]),'index_seconds':round(index_elapsed,2),
           'query_p50_ms':round(sorted(elapsed)[len(elapsed)//2],2),
           'p95_ms':round(sorted(elapsed)[math.ceil(len(elapsed)*.95)-1],2),
           'top1':sum(r==1 for _,r,_ in hits),'top5':sum(r<=5 for _,r,_ in hits),
           'mrr':round(sum(1/r for _,r,_ in hits)/len(hits),4),
           'negative_separation_auc':round(sum((x>y)+.5*(x==y) for _,_,x in hits for y in negative)/(len(hits)*len(negative)),4)}
    print(json.dumps(stats),flush=True)
    (path/(model+'.json')).write_text(json.dumps(stats,indent=2))


if __name__ == '__main__':
    args=argparse.ArgumentParser()
    args.add_argument('model',choices=['nomic','e5','qwen'])
    args.add_argument('--path',type=Path,default=Path('.cache/kairos-models'))
    opts=args.parse_args()
    measure(opts.model,opts.path)
