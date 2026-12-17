"""Recall of `search` and `context` with and without abstention by default (identity-oauth T-03, CA-07): `MEMORY_RETRIEVAL_EVAL=1 python -m memory_platform.tests.run_postgres`
adds it to the report (`default_abstention`) and prints one comparable line, `DEFAULT_ABSTENTION_RESULT {json}`.

Both variants are asked the way an MCP client that does not say `abstain` asks: the request has no `abstain` key, so the server setting `MEMORY_ABSTAIN_DEFAULT` decides.
`off` is that setting at false (today's behaviour); `on` is it at true with the cosine threshold the gate already uses for the provider. Per tool and variant it reports the
recall@1/5/10 and MRR of the positives of `dataset-v1`, the correct abstention over the negatives, the false abstention over the positives, and the answer to the question of the
report of Social Scheduler (`REPORT_QUERY`, a topic the synthetic corpus does not hold). Nothing here changes the product: the decision is applied in T-10.
"""
from __future__ import annotations

from memory_platform.tests.retrieval_eval.run import LIMIT, aggregate

REPORT_QUERY = 'Pinterest permisos'  # the search of the report of Social Scheduler that returned a result about something else
TOOLS = ('search', 'context')
VARIANTS = ('off', 'on')


def request_for(project, text):
    """What a client sends without `abstain`: the same request for both variants, so only the server default differs."""
    return {'project_ids': [project], 'q': text, 'layers': ['episodic', 'documental'], 'semantic': True, 'limit': LIMIT}


def summarize(rows):
    """``rows``: ``{'subset', 'expected', 'ranked'}`` of the positives, plus ``negatives`` / ``false`` counters computed by the caller."""
    return aggregate(rows)['overall']


async def measure_variant(retrieval, tool, actor, project, ids, positives, negatives):
    ask = getattr(retrieval, tool)
    rows, false, with_items = [], 0, 0
    for question in positives:
        answer = await ask(actor, request_for(project, question['q']))
        abstained = answer.get('abstained') is True
        false += 1 if abstained else 0
        with_items += 1 if abstained and answer['items'] else 0
        rows.append({'subset': question['subset'], 'expected': question['expected'], 'ranked': [ids[h['item_id']] for h in answer['items'] if h['item_id'] in ids]})
    correct = 0
    for question in negatives:
        answer = await ask(actor, request_for(project, question['q']))
        abstained = answer.get('abstained') is True
        correct += 1 if abstained else 0
        with_items += 1 if abstained and answer['items'] else 0
    summary = summarize(rows)
    return {'recall@1': summary['recall@1'], 'recall@5': summary['recall@5'], 'recall@10': summary['recall@10'], 'mrr': summary['mrr'],
            'correct_abstention': round(correct / len(negatives), 6) if negatives else 0.0, 'false_abstention': round(false / len(positives), 6) if positives else 0.0,
            'abstained_with_items': with_items, 'positives': len(positives), 'negatives': len(negatives)}


async def measure_report_query(retrieval, tool, actor, project):
    answer = await getattr(retrieval, tool)(actor, request_for(project, REPORT_QUERY))
    return {'abstained': answer.get('abstained') is True, 'abstention': answer.get('abstention'), 'items': len(answer['items']), 'confidence': answer.get('confidence'),
            'first': [h['title'] for h in answer['items'][:3]]}


UNCALIBRATED_REASON = 'no abstention threshold for the model (threshold None): both variants answer the same, so a recall that does not drop says nothing about activating it'


def compare(results, uncalibrated=False):
    """Per tool: the change of each recall metric when the abstention is on (negative = it loses recall) and whether any of them went down (CA-07: «el recall del banco no baja»).

    Without a calibrated threshold the two variants coincide and ``recall_drops`` would read as a false «can be activated»: it is ``None`` with the reason, and ``uncalibrated`` is true.
    """
    out = {}
    for tool, variants in results.items():
        delta = {key: round(variants['on'][key] - variants['off'][key], 6) for key in ('recall@1', 'recall@5', 'recall@10', 'mrr')}
        if uncalibrated:
            out[tool] = {'delta': delta, 'uncalibrated': True, 'recall_drops': None, 'recall_drops_reason': UNCALIBRATED_REASON}
        else:
            out[tool] = {'delta': delta, 'uncalibrated': False, 'recall_drops': any(value < 0 for value in delta.values())}
    return out


async def measure_default_abstention(actor, project, ids, positives, negatives, retrievals):
    """``retrievals``: ``{'off': Retrieval, 'on': Retrieval}``, identical but for `abstain_default`. Returns the ``default_abstention`` section of the report."""
    results, report_query = {}, {}
    for tool in TOOLS:
        results[tool], report_query[tool] = {}, {}
        for variant in VARIANTS:
            results[tool][variant] = await measure_variant(retrievals[variant], tool, actor, project, ids, positives, negatives)
            report_query[tool][variant] = await measure_report_query(retrievals[variant], tool, actor, project)
    # `retrievals_for` leaves `abstain_thresholds` empty when there is no threshold; stand-ins without settings count as calibrated.
    uncalibrated = not getattr(getattr(retrievals['on'], 'settings', None), 'abstain_thresholds', {'calibrated': True})
    return {'results': results, 'uncalibrated': uncalibrated, 'comparison': compare(results, uncalibrated), 'report_query': {'q': REPORT_QUERY, **report_query}}


def retrievals_for(store, settings, provider, threshold):
    """The two variants over the same store: only `abstain_default` (and the threshold it needs) differs."""
    from dataclasses import replace
    from memory_platform.retrieval import Retrieval
    thresholds = {settings.embedding_model: threshold} if threshold is not None else {}
    return {'off': Retrieval(store, replace(settings, abstain_default=False, abstain_thresholds=thresholds), provider),
            'on': Retrieval(store, replace(settings, abstain_default=True, abstain_thresholds=thresholds), provider)}


def result_line(section, model, threshold, simulated):
    """The compact, comparable line: one flat record per tool and variant, plus the report query and the recall drop flag."""
    flat = {tool: {variant: {k: v[k] for k in ('recall@5', 'recall@10', 'mrr', 'correct_abstention', 'false_abstention')} for variant, v in variants.items()}
            for tool, variants in section['results'].items()}
    query = {tool: {variant: {'abstained': a['abstained'], 'items': a['items'], 'abstention': a['abstention']} for variant, a in variants.items()}
             for tool, variants in section['report_query'].items() if tool in TOOLS}
    return {'model': model, 'threshold': threshold, 'simulated': simulated, 'uncalibrated': bool(section.get('uncalibrated')), 'results': flat, 'recall_drops': {t: c['recall_drops'] for t, c in section['comparison'].items()},
            'report_query': {'q': section['report_query']['q'], **query}}
