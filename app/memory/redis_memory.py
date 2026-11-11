import json

import redis

from contextlib import contextmanager

from redis.exceptions import LockError

from app.utils.config import settings
from app.agents.state import ConversationMessage


redis_client = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
)


def get_conversation_key(
    customer_phone: str,
) -> str:

    return f"zoey:conversation:{customer_phone}"


def get_conversation(
    customer_phone: str,
) -> list[ConversationMessage]:

    key = get_conversation_key(
        customer_phone
    )

    value = redis_client.get(key)

    if not value:
        return []

    return json.loads(value)


def save_conversation(
    customer_phone: str,
    conversation: list[ConversationMessage],
) -> None:

    key = get_conversation_key(
        customer_phone
    )

    redis_client.set(
        key,
        json.dumps(conversation),
        ex=60 * 60 * 24 * 30,
    )



@contextmanager
def customer_conversation_lock(customer_phone: str):
    """
    Ensure only one task processes a customer's conversation at a time.

    The lock expires automatically after 30 minutes if a worker crashes.
    A competing task waits up to 60 seconds to acquire the lock.
    """

    lock = redis_client.lock(
        name=f"zoey:customer_lock:{customer_phone}",
        timeout=1800,
        blocking_timeout=60,
        thread_local=False,
    )

    acquired = lock.acquire()

    if not acquired:
        raise TimeoutError(
            f"Could not acquire conversation lock for {customer_phone}"
        )

    try:
        yield
    finally:
        try:
            lock.release()
        except LockError:
            # The lock may already have expired or been released.
            pass
