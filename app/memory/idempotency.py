
import json

from app.memory.redis_memory import (
    redis_client,
    get_conversation_key,
)


MESSAGE_TTL = 60 * 60 * 24 * 7
CONVERSATION_TTL = 60 * 60 * 24 * 30

# A worker has 10 minutes to complete the Sales Agent processing stage.
PROCESSING_LEASE_SECONDS = 600


def get_message_key(message_id: str) -> str:
    return f"zoey:message:{message_id}"


def claim_incoming_message(message_id: str, task_id: str) -> str:
    """
    Atomically claim a WhatsApp message for processing.

    Possible results:
    - claimed: this task owns processing.
    - prepared: a previous task prepared the response; resume sending.
    - already_sent: Meta previously accepted the reply.
    - sending_uncertain: sending started, but its outcome is unknown.
    - duplicate: another task currently owns processing.
    """

    script = """
    local key = KEYS[1]
    local task_id = ARGV[1]
    local message_ttl = tonumber(ARGV[2])
    local lease_seconds = tonumber(ARGV[3])

    local time = redis.call('TIME')
    local now = tonumber(time[1])

    if redis.call('EXISTS', key) == 0 then
        redis.call(
            'HSET', key,
            'status', 'processing',
            'owner', task_id,
            'lease_until', now + lease_seconds
        )
        redis.call('EXPIRE', key, message_ttl)
        return 'claimed'
    end

    local status = redis.call('HGET', key, 'status')

    if status == 'sent' then
        return 'already_sent'
    end

    if status == 'sending' then
        return 'sending_uncertain'
    end

    if status == 'prepared' then
        redis.call('HSET', key, 'owner', task_id)
        return 'prepared'
    end

    if status == 'processing' then
        local owner = redis.call('HGET', key, 'owner')
        local lease_until = tonumber(
            redis.call('HGET', key, 'lease_until') or '0'
        )

        if owner == task_id then
            return 'claimed'
        end

        if lease_until <= now then
            redis.call(
                'HSET', key,
                'owner', task_id,
                'lease_until', now + lease_seconds
            )
            return 'claimed'
        end

        return 'duplicate'
    end

    return 'duplicate'
    """

    return redis_client.eval(
        script,
        1,
        get_message_key(message_id),
        task_id,
        MESSAGE_TTL,
        PROCESSING_LEASE_SECONDS,
    )


def prepare_message(
    message_id: str,
    task_id: str,
    customer_phone: str,
    conversation: list,
    response: str,
    intent: str | None,
) -> bool:
    """
    Save the updated conversation and generated reply atomically.

    This happens before outbound WhatsApp sending begins.
    """

    message_key = get_message_key(message_id)
    conversation_key = get_conversation_key(customer_phone)

    script = """
    if redis.call('HGET', KEYS[1], 'owner') ~= ARGV[1] then
        return 0
    end

    if redis.call('HGET', KEYS[1], 'status') ~= 'processing' then
        return 0
    end

    redis.call(
        'SET', KEYS[2], ARGV[2], 'EX', ARGV[5]
    )

    redis.call(
        'HSET', KEYS[1],
        'status', 'prepared',
        'response', ARGV[3],
        'intent', ARGV[4]
    )

    redis.call('EXPIRE', KEYS[1], ARGV[6])

    return 1
    """

    return bool(
        redis_client.eval(
            script,
            2,
            message_key,
            conversation_key,
            task_id,
            json.dumps(conversation),
            response,
            intent or "",
            CONVERSATION_TTL,
            MESSAGE_TTL,
        )
    )


def mark_message_sending(message_id: str, task_id: str) -> bool:
    """Move a prepared message into the sending state."""

    script = """
    if redis.call('HGET', KEYS[1], 'owner') ~= ARGV[1] then
        return 0
    end

    if redis.call('HGET', KEYS[1], 'status') ~= 'prepared' then
        return 0
    end

    redis.call('HSET', KEYS[1], 'status', 'sending')

    return 1
    """

    return bool(
        redis_client.eval(
            script,
            1,
            get_message_key(message_id),
            task_id,
        )
    )


def mark_message_sent(
    message_id: str,
    task_id: str,
    whatsapp_message_id: str,
) -> bool:
    """
    Record that Meta accepted the outbound WhatsApp message.

    This does not yet confirm delivery to the recipient.
    """

    script = """
    if redis.call('HGET', KEYS[1], 'owner') ~= ARGV[1] then
        return 0
    end

    if redis.call('HGET', KEYS[1], 'status') ~= 'sending' then
        return 0
    end

    redis.call(
        'HSET', KEYS[1],
        'status', 'sent',
        'whatsapp_message_id', ARGV[2]
    )

    return 1
    """

    return bool(
        redis_client.eval(
            script,
            1,
            get_message_key(message_id),
            task_id,
            whatsapp_message_id,
        )
    )


def release_message_claim(message_id: str, task_id: str) -> bool:
    """
    Release a claim only if the task still owns an unprepared message.

    Prepared or sending messages must not be deleted here.
    """

    script = """
    if redis.call('HGET', KEYS[1], 'owner') ~= ARGV[1] then
        return 0
    end

    if redis.call('HGET', KEYS[1], 'status') ~= 'processing' then
        return 0
    end

    return redis.call('DEL', KEYS[1])
    """

    return bool(
        redis_client.eval(
            script,
            1,
            get_message_key(message_id),
            task_id,
        )
    )


def get_message_status(message_id: str) -> dict | None:
    record = redis_client.hgetall(get_message_key(message_id))
    return record or None
