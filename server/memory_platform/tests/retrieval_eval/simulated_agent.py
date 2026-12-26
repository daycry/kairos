"""Does the context serve? A simulated agent reads the text of `context` and uses the memories it needs (memory-learning T-05, CA-19).

It is a rule, not a model. For each question of `dataset-v1`, a memory is *injected* when the text names it (a whole `[ref]` followed by its title) and *used* when,
besides, it is one of those the question expects. What `items` says does not count: the agent only reads the text.

It measures whether the useful memory reaches the agent and how many tokens that costs. It does not measure whether a real model would cite it or answer well, nor whether the
excerpt holds the answer, nor what opening a memory costs.

With and without a budget, compare `answer_tokens` (the whole answer in the longest form in which it is sent), not `injected_tokens` (only the text): without one, `items` repeats
each excerpt. `mrr` and `recall@5` follow the order of the text, and with a budget the text starts with the recent, not with the most relevant: they do not compare either.
The corpus has no validated memories, so their share goes to the others. The suggested budget, 1000, is the smallest round one that also reaches the 72 with 20 validated memories
added and names of project of up to 40 characters (measured apart, T-05).
"""
from __future__ import annotations

import re

from memory_platform.context_budget import CHARS_PER_TOKEN, sent
from memory_platform.errors import MemoryError
from memory_platform.retrieval import decode_ref
from memory_platform.tests.retrieval_eval.default_abstention import request_for
from memory_platform.tests.retrieval_eval.run import aggregate

# Name in the report -> `max_tokens` of the request: the minimum and the four the portal offers. Each one has its row in baseline.json.
BUDGETS = {'no_budget': None, 'budget_800': 800, 'budget_1000': 1000, 'budget_2000': 2000, 'budget_4000': 4000, 'budget_8000': 8000}
NAMED = re.compile(r'^\[([^\]\s]+)\] +\S', re.MULTILINE)


def estimate_tokens(characters):
    return -(-characters // CHARS_PER_TOKEN)


def injected(text, ids):
    """The memories the text names, in order and once each: the dataset key, or the item id of one outside the corpus."""
    found = []
    for ref in NAMED.findall(text):
        try:
            item_id = decode_ref(ref)['item_id']
        except MemoryError:
            continue  # a line of a memory that starts with brackets is not a reference
        found.append(ids.get(item_id, item_id))
    return list(dict.fromkeys(found))


async def measure_usage(retrieval, actor, project, ids, questions, max_tokens=None):
    """`usage_rate` is used / injected (the rate of the spec); `answered_rate`, the part of the expected memories that reached the agent; `missed`, the questions left without theirs."""
    rows, missed, tokens, whole = [], [], 0, 0
    for question in questions:
        request = request_for(project, question['q'])
        if max_tokens is not None:
            request['max_tokens'] = max_tokens
        answer = await retrieval.context(actor, request)
        tokens += estimate_tokens(len(answer['context']))
        whole += estimate_tokens(sent(answer))
        rows.append({'subset': question['subset'], 'expected': question['expected'], 'ranked': injected(answer['context'], ids)})
        if set(question['expected']) - set(rows[-1]['ranked']):
            missed.append(question['id'])
    named = sum(len(row['ranked']) for row in rows)
    used = sum(len(set(row['ranked']) & set(row['expected'])) for row in rows)
    expected = sum(len(set(row['expected'])) for row in rows)
    found = aggregate(rows)['overall']
    return {'max_tokens': max_tokens, 'questions': len(rows), 'recall@5': found['recall@5'], 'mrr': found['mrr'], 'injected': named, 'used': used, 'missed': missed,
            'injected_tokens': tokens, 'answer_tokens': whole,
            'usage_rate': round(used / named, 6) if named else 0.0, 'answered_rate': round(used / expected, 6) if expected else 0.0,
            'tokens_per_useful': round(tokens / used, 2) if used else None, 'answer_tokens_per_useful': round(whole / used, 2) if used else None}


async def measure_budgets(retrieval, actor, project, ids, questions):
    """The `usage` section of the report: one row for each entry of ``BUDGETS``."""
    return {name: await measure_usage(retrieval, actor, project, ids, questions, max_tokens) for name, max_tokens in BUDGETS.items()}
