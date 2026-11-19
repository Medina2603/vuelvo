"""Safe task enqueueing: never break or slow down a request because of background work."""

import logging
import threading

from django.conf import settings
from django.db import connection, transaction

logger = logging.getLogger(__name__)


def _run_inline(task, args, kwargs):
    try:
        task.apply(args=args, kwargs=kwargs)
    except Exception:
        logger.exception("Inline task %s failed", task.name)


def _run_in_thread(task, args, kwargs):
    """No worker (free hosting): run after the response in a daemon thread."""

    def target():
        try:
            _run_inline(task, args, kwargs)
        finally:
            connection.close()

    threading.Thread(target=target, daemon=True, name=f"task-{task.name}").start()


def enqueue(task, *args, **kwargs):
    """Schedule a Celery task after the current transaction commits.

    - With a broker (REDIS_URL): send it to the Celery worker.
    - Without a broker: run it in a background thread so the user never waits for emails,
      Apple pushes or Google Wallet updates (ENQUEUE_IN_THREAD, on by default).
    - If the broker is down: run it inline so the action still succeeds.
    """

    def _send():
        if settings.CELERY_TASK_ALWAYS_EAGER:
            if getattr(settings, "ENQUEUE_IN_THREAD", True):
                _run_in_thread(task, args, kwargs)
            else:
                _run_inline(task, args, kwargs)
            return
        try:
            task.delay(*args, **kwargs)
        except Exception:  # broker down: degrade gracefully
            logger.warning("Broker unavailable, running %s inline", task.name, exc_info=True)
            _run_inline(task, args, kwargs)

    transaction.on_commit(_send)
