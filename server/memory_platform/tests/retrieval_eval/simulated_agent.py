"""Does the context serve? A simulated agent reads the text of `context` and uses the memories it needs (memory-learning T-05, CA-19).

It is a rule, not a model. For each question of `dataset-v1`, a memory is *injected* when the text names it (a whole `[ref]` followed by its title) and *used* when,
besides, it is one of those the question expects. What `items` says does not count: the agent only reads the text.

It measures whether the useful memory reaches the agent and how many tokens that costs. It does not measure whether a real model would cite it or answer well, nor whether the
excerpt holds the answer, nor what opening a memory costs, nor the rest of the answer around the text.
"""
from __future__ import annotations

import re

from memory_platform.errors import MemoryError
from memory_platform.retrieval import decode_ref
from memory_platform.tests.retrieval_eval.default_abstention import request_for
from memory_platform.tests.retrieval_eval.run import aggregate

CHARS_PER_TOKEN = 4  # provisional, until T-01 measures it; it becomes an import of `memory_platform.context_budget` when T-04 is merged
BUDGETS = {'no_budget': None}  # name in the report -> `max_tokens` of the request; the budgets of T-04 are added here, with their row in baseline.json
NAMED = re.compile(r'^\[([^\]\s]+)\] \S', re.MULTILINE)


def estimate_tokens(text):
    return -(-len(text) // CHARS_PER_TOKEN)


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
    """`usage_rate` is used / injected (the rate of the spec); `answered_rate`, the part of the expected memories that reached the agent."""
    rows, tokens = [], 0
    for question in questions:
        request = request_for(project, question['q'])
        if max_tokens is not None:
            request['max_tokens'] = max_tokens
        text = (await retrieval.context(actor, request))['context']
        tokens += estimate_tokens(text)
        rows.append({'subset': question['subset'], 'expected': question['expected'], 'ranked': injected(text, ids)})
    named = sum(len(row['ranked']) for row in rows)
    used = sum(len(set(row['ranked']) & set(row['expected'])) for row in rows)
    expected = sum(len(set(row['expected'])) for row in rows)
    found = aggregate(rows)['overall']
    return {'max_tokens': max_tokens, 'questions': len(rows), 'recall@5': found['recall@5'], 'mrr': found['mrr'], 'injected': named, 'used': used, 'injected_tokens': tokens,
            'usage_rate': round(used / named, 6) if named else 0.0, 'answered_rate': round(used / expected, 6) if expected else 0.0,
            'tokens_per_useful': round(tokens / used, 2) if used else None}


async def measure_budgets(retrieval, actor, project, ids, questions):
    """The `usage` section of the report: one row for each entry of ``BUDGETS``."""
    return {name: await measure_usage(retrieval, actor, project, ids, questions, max_tokens) for name, max_tokens in BUDGETS.items()}
