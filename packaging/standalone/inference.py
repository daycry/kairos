"""Internal service of the standalone package. Embeddings always remain local."""
import asyncio
import contextlib
import json
import math
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
import httpx
import uvicorn

from memory_platform.generation import in_use

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
# Whoever searches does not wait for the worker, which indexes in batches of seconds: one computation of each kind at a time, and two at most (`embed`).
searching, indexing = asyncio.Lock(), asyncio.Lock()
MODEL = os.environ.get('KAIROS_ENCODER', 'multilingual-e5-small')
DIMENSIONS = int(os.environ.get('KAIROS_DIMENSIONS', '384'))
BATCH = 4  # windows of one computation. Another number changes the vectors a little: the model is quantized


def normalized(values):
    norm = math.sqrt(sum(x*x for x in values))
    if len(values) != DIMENSIONS or not norm or not math.isfinite(norm):
        raise ValueError('invalid embedding')
    return [float(x)/norm for x in values]


def load_encoder():
    import numpy as np
    import onnxruntime as rt
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file('/encoder/tokenizer.json')
    tokenizer.enable_truncation(max_length=512, stride=32)
    tokenizer.enable_padding(pad_id=1, pad_token='<pad>')
    options = rt.SessionOptions()
    options.intra_op_num_threads = max(1, min(32, int(os.environ.get('KAIROS_EMBED_THREADS', '2'))))
    session = rt.InferenceSession('/encoder/model.onnx', options, providers=['CPUExecutionProvider'])
    inputs = [i.name for i in session.get_inputs()]

    def split(texts):
        """The windows of 512 tokens of each text."""
        return [[e, *e.overflowing] for e in tokenizer.encode_batch(texts)]

    def compute(chunk):
        mask = np.array([e.attention_mask for e in chunk], dtype=np.int64)
        arrays = {'input_ids': np.array([e.ids for e in chunk], dtype=np.int64),
                  'attention_mask': mask, 'token_type_ids': np.zeros_like(mask)}
        raw = session.run(None, {k: arrays[k] for k in inputs})[0]
        return list((raw*mask[:, :, None]).sum(axis=1)/mask.sum(axis=1)[:, None])

    def join(windows, vectors):
        result = []
        start = 0
        for group in windows:
            result.append(normalized(np.mean(vectors[start:start+len(group)], axis=0)))
            start += len(group)
        return result
    return split, compute, join


@app.get('/health')
def health():
    return {'status':'ready', 'encoder':MODEL, 'dimensions':DIMENSIONS}


@app.post('/api/embed')
async def embed(request: Request):
    body = await request.json()
    texts = body.get('input')
    if body.get('model') != MODEL or not isinstance(texts, list) or not 1 <= len(texts) <= 4 or any(
            not isinstance(text, str) or not 1 <= len(text) <= 8400 for text in texts):
        raise HTTPException(400)
    split, compute, join = app.state.encoder
    search = request.headers.get('x-kairos-caller') == 'query'
    windows = await asyncio.to_thread(split, texts)
    rows = [window for group in windows for window in group]
    # A search of more than one window takes as much memory as a batch of the worker: it takes both turns, so the two never add up. The worker never asks for the turn of the searches.
    waits = not search or len(rows) > 1
    vectors = []
    async with searching if search else contextlib.nullcontext():
        for offset in range(0, len(rows), BATCH):
            async with indexing if waits else contextlib.nullcontext():
                if search and await request.is_disconnected():
                    raise HTTPException(503)  # whoever searched gave up while it waited: nobody reads this
                vectors += await asyncio.to_thread(compute, rows[offset:offset+BATCH])
    return {'embeddings': await asyncio.to_thread(join, windows, vectors)}


def generation_request(body, config):
    provider = config['provider']
    if config['model'] != body.get('model'):
        raise HTTPException(503)  # after `reconfigure`, until the worker restarts with the new model: its job is tried again instead of failing for good
    if provider == 'off':
        raise HTTPException(403)
    messages = body['messages']
    schema = body['format']
    limit = min(int(body.get('options', {}).get('num_predict', 2048)), 8192)
    if provider == 'anthropic':
        headers = {'x-api-key':config['key'], 'anthropic-version':'2023-06-01'}
        payload = {'model':config['model'], 'max_tokens':limit,
                   'messages':[m for m in messages if m['role'] != 'system'],
                   'system':'\n'.join(m['content'] for m in messages if m['role']=='system'),
                   'tools':[{'name':'submit_result', 'description':'Return the requested JSON.', 'input_schema':schema}],
                   'tool_choice':{'type':'tool','name':'submit_result'}}
        return 'https://api.anthropic.com/v1/messages', headers, payload
    if provider == 'openai':
        base = 'https://api.openai.com/v1'
    elif provider == 'opencode':
        base = 'https://opencode.ai/inference/openai/v1'
    elif provider == 'local':
        base = config['endpoint']
    else:
        raise HTTPException(400)
    headers = {'Authorization':'Bearer '+config['key']} if config['key'] else {}
    if provider == 'opencode':
        headers['User-Agent'] = 'Kairos/standalone'
    payload = {'model':config['model'], 'messages':messages,
               'response_format':{'type':'json_schema','json_schema':{'name':'kairos_result','schema':schema}}}
    if provider == 'openai':
        payload.update(max_completion_tokens=limit, store=False)
    else:
        payload['max_tokens'] = limit
    return base+'/chat/completions', headers, payload


def generation_result(value, provider):
    usage = value.get('usage', {})
    if provider == 'anthropic':
        if value.get('stop_reason') != 'tool_use':
            raise ValueError()
        results = [b['input'] for b in value['content'] if b['type']=='tool_use' and b['name']=='submit_result']
        if len(results) != 1:
            raise ValueError()
        text = json.dumps(results[0], ensure_ascii=False)
        prompt, output = usage.get('input_tokens'), usage.get('output_tokens')
    else:
        choice = value['choices'][0]
        if choice['finish_reason'] != 'stop':
            raise ValueError()
        text = choice['message']['content']
        prompt, output = usage.get('prompt_tokens'), usage.get('completion_tokens')
    if not isinstance(json.loads(text), dict):
        raise ValueError()
    return {'message':{'content':text}, 'done':True, 'done_reason':'stop',
            'prompt_eval_count':prompt, 'eval_count':output}


@app.post('/api/chat')
async def chat(request: Request):
    if not Path('/state/installed.json').exists():
        raise HTTPException(403)
    try:
        config = in_use(json.loads(Path('/provider/generation.json').read_text()), json.loads(Path('/state/installed.json').read_text()))
        url, headers, payload = generation_request(await request.json(), config)
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=165) as client:
            response = await client.post(url, headers=headers, json=payload)
            if response.status_code == 429:
                delay = response.headers.get('retry-after')
                raise HTTPException(429, headers={'Retry-After': delay} if delay else None)
            if response.status_code != 200:
                raise HTTPException(400 if response.status_code < 500 else 503)
            return generation_result(response.json(), config['provider'])
    except (OSError, httpx.HTTPError, IndexError, KeyError, TypeError, ValueError):
        raise HTTPException(502) from None


if __name__ == '__main__':
    app.state.encoder = load_encoder()
    app.state.encoder[1](app.state.encoder[0](['query: Kairos'])[0])
    uvicorn.run(app, host='0.0.0.0', port=8090, access_log=False, proxy_headers=False)
