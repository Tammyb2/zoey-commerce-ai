
import pytest

import app.tasks.tasks as tasks_module

from contextlib import contextmanager
import pytest

CUSTOMER_PHONE = "2348012345678"
MESSAGE_ID = "wamid.TEST001"
CUSTOMER_MESSAGE = "I need a phone"
AGENT_RESPONSE = "What type of phone are you looking for?"
AGENT_INTENT = "product_inquiry"
WHATSAPP_MESSAGE_ID = "wamid.test_message_123"


def valid_payload():
    return {
        "customer_phone": CUSTOMER_PHONE,
        "message": CUSTOMER_MESSAGE,
        "message_id": MESSAGE_ID,
    }


def patch_successful_processing(monkeypatch, history=None):
    if history is None:
        history = [{"role": "customer", "content": "Hello"}]

    captured = {}

    def fake_claim_incoming_message(message_id, task_id):
        assert message_id == MESSAGE_ID
        captured["task_id"] = task_id
        return "claimed"

    def fake_get_conversation(customer_phone):
        assert customer_phone == CUSTOMER_PHONE
        return history.copy()

    def fake_run_sales_agent_sync(
        customer_phone,
        message,
        conversation_history,
    ):
        assert customer_phone == CUSTOMER_PHONE
        assert message == CUSTOMER_MESSAGE
        assert conversation_history == history

        return {
            "response": AGENT_RESPONSE,
            "intent": AGENT_INTENT,
        }

    def fake_prepare_message(
        message_id,
        task_id,
        customer_phone,
        conversation,
        response,
        intent,
    ):
        assert message_id == MESSAGE_ID
        assert task_id == captured["task_id"]
        assert customer_phone == CUSTOMER_PHONE
        assert response == AGENT_RESPONSE
        assert intent == AGENT_INTENT

        captured["conversation"] = conversation.copy()
        captured["prepared"] = True

        return True

    def fake_mark_message_sending(message_id, task_id):
        assert message_id == MESSAGE_ID
        assert task_id == captured["task_id"]
        captured["sending"] = True
        return True

    def fake_send_whatsapp_text_message(recipient_phone, message):
        assert recipient_phone == CUSTOMER_PHONE
        assert message == AGENT_RESPONSE
        captured["send_called"] = True
        return WHATSAPP_MESSAGE_ID

    def fake_mark_message_sent(
        message_id,
        task_id,
        whatsapp_message_id,
    ):
        assert message_id == MESSAGE_ID
        assert task_id == captured["task_id"]
        assert whatsapp_message_id == WHATSAPP_MESSAGE_ID
        captured["sent"] = True
        return True

    monkeypatch.setattr(
        tasks_module,
        "claim_incoming_message",
        fake_claim_incoming_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "get_conversation",
        fake_get_conversation,
    )
    monkeypatch.setattr(
        tasks_module,
        "run_sales_agent_sync",
        fake_run_sales_agent_sync,
    )
    monkeypatch.setattr(
        tasks_module,
        "prepare_message",
        fake_prepare_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sending",
        fake_mark_message_sending,
    )
    monkeypatch.setattr(
        tasks_module,
        "send_whatsapp_text_message",
        fake_send_whatsapp_text_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sent",
        fake_mark_message_sent,
    )

    return captured


def test_process_whatsapp_message_success(monkeypatch):
    captured = patch_successful_processing(monkeypatch)

    result = tasks_module.process_whatsapp_message(valid_payload()) # type: ignore

    assert result["status"] == "processed"
    assert result["customer_phone"] == CUSTOMER_PHONE
    assert result["intent"] == AGENT_INTENT
    assert result["response"] == AGENT_RESPONSE
    assert result["whatsapp_message_id"] == WHATSAPP_MESSAGE_ID

    assert captured["prepared"] is True
    assert captured["sending"] is True
    assert captured["send_called"] is True
    assert captured["sent"] is True

    assert captured["conversation"] == [
        {"role": "customer", "content": "Hello"},
        {"role": "customer", "content": CUSTOMER_MESSAGE},
        {"role": "assistant", "content": AGENT_RESPONSE},
    ]


@pytest.mark.parametrize(
    "claim_status",
    [
        "already_sent",
        "duplicate",
        "sending_uncertain",
    ],
)
def test_duplicate_or_uncertain_message_is_not_processed(
    monkeypatch,
    claim_status,
):
    monkeypatch.setattr(
        tasks_module,
        "claim_incoming_message",
        lambda message_id, task_id: claim_status,
    )

    def unexpected_call(*args, **kwargs):
        pytest.fail("The Sales Agent or sender should not be called")

    monkeypatch.setattr(
        tasks_module,
        "run_sales_agent_sync",
        unexpected_call,
    )
    monkeypatch.setattr(
        tasks_module,
        "send_whatsapp_text_message",
        unexpected_call,
    )

    result = tasks_module.process_whatsapp_message(valid_payload()) # type: ignore

    assert result["status"] == claim_status
    assert result["message_id"] == MESSAGE_ID
    assert result["customer_phone"] == CUSTOMER_PHONE


def test_prepared_message_reuses_cached_response(monkeypatch):
    captured = {}

    def fake_claim_incoming_message(message_id, task_id):
        captured["task_id"] = task_id
        return "prepared"

    def fake_get_message_status(message_id):
        assert message_id == MESSAGE_ID
        return {
            "status": "prepared",
            "response": AGENT_RESPONSE,
            "intent": AGENT_INTENT,
        }

    def fake_mark_message_sending(message_id, task_id):
        assert message_id == MESSAGE_ID
        assert task_id == captured["task_id"]
        return True

    def fake_send_whatsapp_text_message(recipient_phone, message):
        assert recipient_phone == CUSTOMER_PHONE
        assert message == AGENT_RESPONSE
        captured["send_called"] = True
        return WHATSAPP_MESSAGE_ID

    def fake_mark_message_sent(
        message_id,
        task_id,
        whatsapp_message_id,
    ):
        assert whatsapp_message_id == WHATSAPP_MESSAGE_ID
        captured["sent"] = True
        return True

    def unexpected_agent_call(*args, **kwargs):
        pytest.fail("The Sales Agent must not run for a prepared message")

    monkeypatch.setattr(
        tasks_module,
        "claim_incoming_message",
        fake_claim_incoming_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "get_message_status",
        fake_get_message_status,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sending",
        fake_mark_message_sending,
    )
    monkeypatch.setattr(
        tasks_module,
        "send_whatsapp_text_message",
        fake_send_whatsapp_text_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sent",
        fake_mark_message_sent,
    )
    monkeypatch.setattr(
        tasks_module,
        "run_sales_agent_sync",
        unexpected_agent_call,
    )

    result = tasks_module.process_whatsapp_message(valid_payload()) # type: ignore

    assert result["status"] == "processed"
    assert result["intent"] == AGENT_INTENT
    assert result["response"] == AGENT_RESPONSE
    assert result["whatsapp_message_id"] == WHATSAPP_MESSAGE_ID
    assert captured["send_called"] is True
    assert captured["sent"] is True


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        (
            {
                "message": CUSTOMER_MESSAGE,
                "message_id": MESSAGE_ID,
            },
            "customer_phone is required",
        ),
        (
            {
                "customer_phone": CUSTOMER_PHONE,
                "message_id": MESSAGE_ID,
            },
            "message is required",
        ),
        (
            {
                "customer_phone": CUSTOMER_PHONE,
                "message": CUSTOMER_MESSAGE,
            },
            "message_id is required",
        ),
        (
            {},
            "customer_phone is required",
        ),
    ],
)
def test_process_whatsapp_message_rejects_invalid_payload(
    payload,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        tasks_module.process_whatsapp_message(payload) # type: ignore


def test_agent_failure_releases_processing_claim(monkeypatch):
    captured = {}

    monkeypatch.setattr(
        tasks_module,
        "claim_incoming_message",
        lambda message_id, task_id: "claimed",
    )
    monkeypatch.setattr(
        tasks_module,
        "get_conversation",
        lambda customer_phone: [],
    )

    def fake_run_sales_agent_sync(**kwargs):
        raise RuntimeError("Sales Agent failed")

    def fake_release_message_claim(message_id, task_id):
        captured["released"] = True
        return True

    def unexpected_prepare(*args, **kwargs):
        pytest.fail("A failed agent run must not prepare a message")

    monkeypatch.setattr(
        tasks_module,
        "run_sales_agent_sync",
        fake_run_sales_agent_sync,
    )
    monkeypatch.setattr(
        tasks_module,
        "release_message_claim",
        fake_release_message_claim,
    )
    monkeypatch.setattr(
        tasks_module,
        "prepare_message",
        unexpected_prepare,
    )

    with pytest.raises(RuntimeError, match="Sales Agent failed"):
        tasks_module.process_whatsapp_message(valid_payload()) # type: ignore

    assert captured["released"] is True


def test_send_failure_does_not_mark_message_as_sent(monkeypatch):
    captured = {}

    def fake_claim(message_id, task_id):
        captured["task_id"] = task_id
        return "claimed"

    monkeypatch.setattr(
        tasks_module,
        "claim_incoming_message",
        fake_claim,
    )
    monkeypatch.setattr(
        tasks_module,
        "get_conversation",
        lambda customer_phone: [],
    )
    monkeypatch.setattr(
        tasks_module,
        "run_sales_agent_sync",
        lambda **kwargs: {
            "response": AGENT_RESPONSE,
            "intent": AGENT_INTENT,
        },
    )
    monkeypatch.setattr(
        tasks_module,
        "prepare_message",
        lambda **kwargs: True,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sending",
        lambda message_id, task_id: True,
    )

    def fake_send_whatsapp_text_message(**kwargs):
        raise RuntimeError("WhatsApp sending failed")

    def unexpected_mark_sent(*args, **kwargs):
        pytest.fail("A failed send must not be marked as sent")

    def unexpected_release(*args, **kwargs):
        pytest.fail("A prepared message must not have its claim released")

    monkeypatch.setattr(
        tasks_module,
        "send_whatsapp_text_message",
        fake_send_whatsapp_text_message,
    )
    monkeypatch.setattr(
        tasks_module,
        "mark_message_sent",
        unexpected_mark_sent,
    )
    monkeypatch.setattr(
        tasks_module,
        "release_message_claim",
        unexpected_release,
    )

    with pytest.raises(RuntimeError, match="WhatsApp sending failed"):
        tasks_module.process_whatsapp_message(valid_payload()) # type: ignore

@pytest.fixture(autouse=True)
def mock_customer_conversation_lock(monkeypatch):

    @contextmanager
    def fake_lock(customer_phone):
        yield

    monkeypatch.setattr(
        tasks_module,
        "customer_conversation_lock",
        fake_lock,
    )