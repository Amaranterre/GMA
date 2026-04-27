import json
import logging
import re
import threading
import time

import lark_oapi as lark
from lark_oapi.api.contact.v3 import GetUserRequest
from lark_oapi.api.im.v1 import (
    ReplyMessageRequest,
    ReplyMessageRequestBody,
)

import agent
import config

log = logging.getLogger(__name__)

_seen_events: dict[str, float] = {}
_seen_lock = threading.Lock()

_user_name_cache: dict[str, str] = {}
_user_cache_lock = threading.Lock()

_lark_client: lark.Client | None = None


def _get_lark_client() -> lark.Client:
    global _lark_client
    if _lark_client is None:
        _lark_client = (
            lark.Client.builder()
            .app_id(config.FEISHU_APP_ID)
            .app_secret(config.FEISHU_APP_SECRET)
            .log_level(lark.LogLevel.INFO)
            .build()
        )
    return _lark_client


def _is_duplicate(event_id: str) -> bool:
    now = time.time()
    with _seen_lock:
        if event_id in _seen_events:
            return True
        _seen_events[event_id] = now
        if len(_seen_events) > 1000:
            expired = [
                k
                for k, v in _seen_events.items()
                if now - v > config.DEDUP_TTL_SECONDS
            ]
            for k in expired:
                del _seen_events[k]
    return False


def _extract_text(content_json: str) -> str:
    try:
        data = json.loads(content_json)
        text = data.get("text", "")
    except (json.JSONDecodeError, TypeError):
        return ""
    text = re.sub(r"@_user_\d+", "", text).strip()
    return text


def _resolve_user_name(open_id: str) -> str:
    with _user_cache_lock:
        if open_id in _user_name_cache:
            return _user_name_cache[open_id]

    try:
        request = GetUserRequest.builder().user_id(open_id).user_id_type("open_id").build()
        response = _get_lark_client().contact.v3.user.get(request)
        if response.success() and response.data and response.data.user:
            name = response.data.user.name or open_id
        else:
            log.warning("获取用户名失败: %s", response.msg if response else "unknown")
            name = open_id
    except Exception:
        log.exception("获取用户名异常")
        name = open_id

    with _user_cache_lock:
        _user_name_cache[open_id] = name
    return name


def _reply_message(message_id: str, text: str) -> None:
    try:
        request = (
            ReplyMessageRequest.builder()
            .message_id(message_id)
            .request_body(
                ReplyMessageRequestBody.builder()
                .content(json.dumps({"text": text}))
                .msg_type("text")
                .build()
            )
            .build()
        )
        response = _get_lark_client().im.v1.message.reply(request)
        if not response.success():
            log.error(
                "回复消息失败: code=%s msg=%s", response.code, response.msg
            )
    except Exception:
        log.exception("回复消息异常")


def _handle_message(data: lark.im.v1.P2ImMessageReceiveV1) -> None:
    event_id = data.header.event_id
    if _is_duplicate(event_id):
        return

    event = data.event
    if not event or not event.message:
        return

    msg = event.message
    if msg.message_type != "text":
        return

    sender = event.sender
    if not sender or not sender.sender_id:
        return
    open_id = sender.sender_id.open_id

    text = _extract_text(msg.content)
    if not text:
        return

    user_name = _resolve_user_name(open_id)
    log.info("收到消息: user=%s text=%s", user_name, text)

    reply = agent.process_message(text, open_id, user_name)
    _reply_message(msg.message_id, reply)


def start_bot() -> None:
    handler = (
        lark.EventDispatcherHandler.builder(
            config.FEISHU_ENCRYPT_KEY, config.FEISHU_VERIFICATION_TOKEN
        )
        .register_p2_im_message_receive_v1(_handle_message)
        .build()
    )

    ws_client = lark.ws.Client(
        config.FEISHU_APP_ID,
        config.FEISHU_APP_SECRET,
        event_handler=handler,
        log_level=lark.LogLevel.INFO,
    )

    log.info("飞书 bot 启动中...")
    ws_client.start()
