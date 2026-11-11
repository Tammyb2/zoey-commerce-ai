
import asyncio
from typing import Any

from app.agents.sales_agent import (
    run_sales_agent,
    ConversationMessage,
)
from app.memory.redis_memory import (
    get_conversation,
    customer_conversation_lock,
)
from app.memory.idempotency import (
    claim_incoming_message,
    prepare_message,
    mark_message_sending,
    mark_message_sent,
    release_message_claim,
    get_message_status,
)
from app.tasks.celery_worker import celery_app
from app.utils.logger import logger
from app.services.whatsapp import send_whatsapp_text_message


@celery_app.task(
    name="zoey.process_whatsapp_message",
    bind=True,
    autoretry_for=(ConnectionError, TimeoutError),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def process_whatsapp_message(self, payload: dict[str, Any]):
    task_id = str(self.request.id or "direct-call")

    logger.info(
        "processing_whatsapp_message",
        task_id=task_id,
    )

    customer_phone = payload.get("customer_phone")
    message = payload.get("message")
    message_id = payload.get("message_id")

    if not customer_phone:
        raise ValueError("customer_phone is required")

    if not message:
        raise ValueError("message is required")

    if not message_id:
        raise ValueError("message_id is required")

    logger.info(
        "customer_message_extracted",
        task_id=task_id,
        customer_phone=customer_phone,
        message_id=message_id,
    )

    # Serialize processing for this customer.
    # Different customers can still be processed concurrently.
    with customer_conversation_lock(customer_phone):

        claim_status = claim_incoming_message(
            message_id=message_id,
            task_id=task_id,
        )

        if claim_status in (
            "already_sent",
            "duplicate",
            "sending_uncertain",
        ):
            logger.info(
                "whatsapp_message_not_reprocessed",
                task_id=task_id,
                message_id=message_id,
                claim_status=claim_status,
            )

            return {
                "status": claim_status,
                "task_id": task_id,
                "message_id": message_id,
                "customer_phone": customer_phone,
            }

        if claim_status == "prepared":
            message_record = get_message_status(message_id)

            if (
                not message_record
                or not message_record.get("response")
            ):
                raise RuntimeError(
                    "Prepared WhatsApp message has no cached response"
                )

            response = message_record["response"]
            intent = message_record.get("intent") or None

            logger.info(
                "cached_sales_agent_response_reused",
                task_id=task_id,
                message_id=message_id,
            )

        elif claim_status == "claimed":
            try:
                conversation_history = get_conversation(
                    customer_phone
                )

                result = run_sales_agent_sync(
                    customer_phone=customer_phone,
                    message=message,
                    conversation_history=conversation_history,
                )

                response = result["response"]
                intent = result.get("intent")

                updated_conversation = conversation_history.copy()

                updated_conversation.extend(
                    [
                        {
                            "role": "customer",
                            "content": message,
                        },
                        {
                            "role": "assistant",
                            "content": response,
                        },
                    ]
                )

                prepared = prepare_message(
                    message_id=message_id,
                    task_id=task_id,
                    customer_phone=customer_phone,
                    conversation=updated_conversation,
                    response=response,
                    intent=intent,
                )

                if not prepared:
                    raise RuntimeError(
                        "Could not prepare incoming WhatsApp message"
                    )

                logger.info(
                    "whatsapp_message_prepared",
                    task_id=task_id,
                    message_id=message_id,
                )

            except Exception:
                release_message_claim(
                    message_id=message_id,
                    task_id=task_id,
                )
                raise

        else:
            raise RuntimeError(
                f"Unexpected message claim status: {claim_status}"
            )

        sending_started = mark_message_sending(
            message_id=message_id,
            task_id=task_id,
        )

        if not sending_started:
            raise RuntimeError(
                "Could not mark WhatsApp message as sending"
            )

        recipient_phone = customer_phone.removeprefix("+")

        whatsapp_message_id = send_whatsapp_text_message(
            recipient_phone=recipient_phone,
            message=response,
        )

        marked_sent = mark_message_sent(
            message_id=message_id,
            task_id=task_id,
            whatsapp_message_id=whatsapp_message_id,
        )

        if not marked_sent:
            raise RuntimeError(
                "WhatsApp was accepted by Meta, but the Redis "
                "message status could not be updated"
            )

        logger.info(
            "whatsapp_reply_sent",
            task_id=task_id,
            customer_phone=customer_phone,
            message_id=message_id,
            whatsapp_message_id=whatsapp_message_id,
        )

        return {
            "status": "processed",
            "task_id": task_id,
            "customer_phone": customer_phone,
            "intent": intent,
            "response": response,
            "whatsapp_message_id": whatsapp_message_id,
        }


def run_sales_agent_sync(
    customer_phone: str,
    message: str,
    conversation_history: list[ConversationMessage],
):
    return asyncio.run(
        run_sales_agent(
            customer_phone=customer_phone,
            message=message,
            conversation_history=conversation_history,
        )
    )
