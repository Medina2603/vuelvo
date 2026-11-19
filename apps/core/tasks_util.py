"""Safe task enqueueing: never break a request because the broker is down."""

import logging

from django.db import transaction

logger = logging.getLogger(__name__)


def enqueue(task, *args, **kwargs):
    """Schedule a Celery task after the current transaction commits.

    If the broker is unreachable the task runs inline so the user action still succeeds.
    """

    def _send():
        try:
            task.delay(*args, **kwargs)
        except Exception:  # broker down: degrade gracefully
            logger.warning("Broker unavailable, running %s inline", task.name, exc_info=True)
            try:
                task.apply(args=args, kwargs=kwargs)
            except Exception:
                logger.exception("Inline task %s failed", task.name)

    transaction.on_commit(_send)
