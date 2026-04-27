import json
import logging
import re

from openai import OpenAI

import config
import skills

log = logging.getLogger(__name__)

_client = OpenAI(base_url=config.OPENAI_BASE_URL, api_key=config.OPENAI_API_KEY)

SYSTEM_PROMPT = """\
你是一个 GPU 资源管理助手，运行在飞书群聊中，帮助用户管理集群的 GPU 锁定。

## 集群信息
- 当前只有一个集群：**a800**，共 8 张 A800 GPU（编号 0-7）
- 如果用户未指定主机名，默认使用 a800

## 规则
- 始终用中文回复，禁止输出任何思考过程
- 使用飞书兼容的 Markdown 格式：**粗体** 强调关键信息，- 开头的列表
- 当用户请求 lock 时，调用 lock_gpu 工具；请求 unlock 时调用 unlock_gpu；请求 status 时调用 get_status
- lock 成功后，回复确认信息并附上 unlock 提示
- status 时，列出**每一张** GPU（包括未锁定的），每张一行
- 状态格式：GPU{id}：{锁定状态}｜显存 {used}/{total} MB｜利用率 {util}%｜进程 {count}（详情）
- 锁定状态：未锁定 / 已锁定（用户名）
- 已锁定的 GPU 显示剩余时间和到期时间（北京时间 HH:MM）
- 如果锁定冲突，说明谁持有锁以及何时过期
- 时间单位换算：h=小时, m/min=分钟, d=天。例如 2h=120分钟, 30min=30分钟, 1d=1440分钟
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lock_gpu",
            "description": "在指定主机上为用户锁定 GPU 一段时间",
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {
                        "type": "string",
                        "description": "主机名，如 h100-1",
                    },
                    "gpu_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "要锁定的 GPU 编号列表",
                    },
                    "duration_minutes": {
                        "type": "integer",
                        "description": "锁定时长（分钟）",
                    },
                },
                "required": ["host", "gpu_ids", "duration_minutes"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "unlock_gpu",
            "description": "解锁指定主机上的 GPU",
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {
                        "type": "string",
                        "description": "主机名，如 h100-1",
                    },
                    "gpu_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "要解锁的 GPU 编号列表",
                    },
                },
                "required": ["host", "gpu_ids"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_status",
            "description": "查询指定主机的 GPU 状态（锁定信息 + nvidia-smi 实时数据）",
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {
                        "type": "string",
                        "description": "主机名，如 h100-1",
                    },
                },
                "required": ["host"],
                "additionalProperties": False,
            },
        },
    },
]

_SKILL_DISPATCH = {
    "lock_gpu": lambda args, uid, uname: skills.skill_lock(
        args["host"], args["gpu_ids"], args["duration_minutes"], uid, uname
    ),
    "unlock_gpu": lambda args, uid, _uname: skills.skill_unlock(
        args["host"], args["gpu_ids"], uid
    ),
    "get_status": lambda args, _uid, _uname: skills.skill_status(args["host"]),
}

MAX_ITERATIONS = 5

_THINK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


def _strip_think(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def process_message(user_text: str, user_id: str, user_name: str) -> str:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"[用户: {user_name}]\n{user_text}",
        },
    ]

    for _ in range(MAX_ITERATIONS):
        try:
            response = _client.chat.completions.create(
                model=config.OPENAI_MODEL,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
            )
        except Exception:
            log.exception("OpenAI API 调用失败")
            return "AI 服务暂时不可用，请稍后重试。"

        choice = response.choices[0]

        if choice.finish_reason == "stop" or not choice.message.tool_calls:
            return _strip_think(choice.message.content or "（无回复）")

        messages.append(choice.message)

        for tc in choice.message.tool_calls:
            fn_name = tc.function.name
            try:
                fn_args = json.loads(tc.function.arguments)
            except json.JSONDecodeError:
                tool_result = json.dumps({"error": "参数解析失败"})
            else:
                dispatcher = _SKILL_DISPATCH.get(fn_name)
                if dispatcher:
                    try:
                        tool_result = dispatcher(fn_args, user_id, user_name)
                    except Exception as e:
                        log.exception("Skill %s 执行失败", fn_name)
                        tool_result = json.dumps(
                            {"error": str(e)}, ensure_ascii=False
                        )
                else:
                    tool_result = json.dumps({"error": f"未知工具: {fn_name}"})

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": tool_result,
                }
            )

    return "处理超时，请重试。"
