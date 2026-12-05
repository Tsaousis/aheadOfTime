"""Windsurance chat: Mistral Large 4 talks to the broker and calls the same tools as the MCP server."""
import json
import os
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from mistralai.client import Mistral
from pydantic import BaseModel

from advisor import multiagent
from advisor.mcp_server import RUNS, _summary

router = APIRouter()
CHATS = {}
PAGE = Path(__file__).with_name("chat.html")
SYSTEM = (
    "You are Windsurance, a GPU-outage cover assistant for compute brokers. Windsurance covers the outage hours an "
    "operator SLA does not refund. For any quote request call quote_cover with the broker's request in plain English. "
    "Then answer in at most 5 short lines: the recommended premium, the range across outage scenarios, the critic's "
    "verdict, and one negotiation tip. Round money to whole dollars and do not print run ids. The page already shows the chart and the quote table, so do not repeat them. "
    "End by asking the broker to approve, reject or counter. On 'approve' call approve_quote, on 'reject' call "
    "reject_quote, on any counter-offer call counter_offer. Use the latest run_id. Never invent numbers."
)
TOOLS = [
    {"type": "function", "function": {"name": "quote_cover", "description": "Run the multi-agent desk on a broker request.",
     "parameters": {"type": "object", "properties": {"request": {"type": "string"}}, "required": ["request"]}}},
    {"type": "function", "function": {"name": "counter_offer", "description": "Revise the recommendation with the broker's note.",
     "parameters": {"type": "object", "properties": {"run_id": {"type": "string"}, "note": {"type": "string"}},
                    "required": ["run_id", "note"]}}},
    {"type": "function", "function": {"name": "approve_quote", "description": "Broker approves the quote.",
     "parameters": {"type": "object", "properties": {"run_id": {"type": "string"}}, "required": ["run_id"]}}},
    {"type": "function", "function": {"name": "reject_quote", "description": "Broker rejects the quote.",
     "parameters": {"type": "object", "properties": {"run_id": {"type": "string"}}, "required": ["run_id"]}}},
]


def _tool(chat, name, args):
    ev = chat["events"]
    if name == "quote_cover":
        ev.append({"type": "tool", "name": name, "steps": []})
        r = multiagent.run(args["request"], on_step=lambda a, o: ev[-1]["steps"].append(a))
    elif name == "counter_offer":
        ev.append({"type": "tool", "name": name, "steps": ["drafter"]})
        r = multiagent.counter(RUNS[args["run_id"]], args["note"])
    else:
        ok = name == "approve_quote"
        multiagent.approve(args["run_id"], "broker (chat)", ok)
        RUNS[args["run_id"]]["draft"]["status"] = "approved_by_broker" if ok else "rejected_by_broker"
        ev.append({"type": "status", "status": RUNS[args["run_id"]]["draft"]["status"],
                   "trace_url": RUNS[args["run_id"]]["trace_url"]})
        return {"status": RUNS[args["run_id"]]["draft"]["status"]}
    RUNS[r["trace_id"]] = r
    s = _summary(r)
    ev[-1].update(done=True, result={**s, "history": r["forecast"].get("history"), "quotes": r["quotes"]})
    return {k: v for k, v in s.items() if k != "forecast_path"}


def _turn(chat):
    client = Mistral(api_key=os.environ["MISTRAL_API_KEY"])
    try:
        for _ in range(4):
            res = client.chat.complete(model=multiagent.MODEL, messages=chat["messages"], tools=TOOLS,
                                       tool_choice="auto", temperature=0.2)
            m = res.choices[0].message
            calls = m.tool_calls or []
            chat["messages"].append({"role": "assistant", "content": m.content if isinstance(m.content, str) else "",
                                     "tool_calls": [{"id": c.id, "type": "function", "function": {
                                         "name": c.function.name, "arguments": c.function.arguments}} for c in calls]})
            if not calls:
                c = m.content
                text = c if isinstance(c, str) else "".join(
                    getattr(x, "text", "") or "" for x in c if getattr(x, "type", "text") == "text")
                chat["messages"][-1]["content"] = text
                chat["events"].append({"type": "assistant", "text": text})
                break
            for c in calls:
                args = c.function.arguments
                out = _tool(chat, c.function.name, json.loads(args) if isinstance(args, str) else args)
                chat["messages"].append({"role": "tool", "name": c.function.name, "tool_call_id": c.id,
                                         "content": json.dumps(out, default=str)})
    except Exception as e:
        chat["events"].append({"type": "error", "text": str(e)})
    chat["busy"] = False


class Msg(BaseModel):
    chat_id: str | None = None
    text: str


@router.get("/chat")
def page():
    return FileResponse(PAGE)


@router.post("/api/chat")
def send(msg: Msg):
    cid = msg.chat_id or uuid.uuid4().hex[:8]
    chat = CHATS.setdefault(cid, {"messages": [{"role": "system", "content": SYSTEM}], "events": [], "busy": False})
    if chat["busy"]:
        raise HTTPException(409, "busy")
    chat["messages"].append({"role": "user", "content": msg.text})
    chat["events"].append({"type": "user", "text": msg.text})
    chat["busy"] = True
    threading.Thread(target=_turn, args=(chat,), daemon=True).start()
    return {"chat_id": cid}


@router.get("/api/chat/{cid}")
def poll(cid: str):
    if cid not in CHATS:
        raise HTTPException(404)
    c = CHATS[cid]
    return {"events": c["events"], "busy": c["busy"]}
