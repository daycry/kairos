"""Routes of the portal that answer «what happened, what needs me, what is broken» (identity-oauth, DC-11): the filters A2 and A3 of the collections."""
from typing import Annotated, Literal

from fastapi import Depends, Query
from pydantic import AwareDatetime


# ---- A2 and A3: the optional parameters each collection of the portal gains. Without them the answer is the one of before. ----
async def recent_filters(
        order: Annotated[Literal['recent'] | None, Query(description='`recent`: the newest first, by `(date, id)`, with a cursor of its own. Without it the order is by id, as before.')] = None,
        since: Annotated[AwareDatetime | None, Query(description='Only with `order=recent`: from this instant on (included), with timezone.')] = None):
    return {'order': order, 'since': since}


async def validation_filter(
        validation_status: Annotated[Literal['observed', 'unverified', 'validated'] | None, Query(description='Only the memories with this validation status, filtered in the server before the page.')] = None):
    return {'validation_status': validation_status}


async def job_filters(state: Annotated[Literal['pending', 'running', 'succeeded', 'failed', 'unknown'] | None, Query(description='Only the jobs in this state, filtered in the server before the page.')] = None,
                      recent: dict = Depends(recent_filters)):
    return {'state': state, **recent}


async def note_filters(validation: dict = Depends(validation_filter), recent: dict = Depends(recent_filters)):
    return {**validation, **recent}


async def no_filters():
    return {}


COLLECTION_FILTERS = {'notes': note_filters, 'rules': validation_filter, 'jobs': job_filters, 'sessions': recent_filters, 'activity-log': recent_filters, 'history': recent_filters}


def collection_filters(kind):
    """The dependency with the parameters of A2 and A3 of a collection: `{name: value}`, None for the ones that were not sent."""
    return COLLECTION_FILTERS.get(kind, no_filters)
