#!/usr/bin/env python3
"""Logbook helper for @uffbasse069_testbot only.

Token never appears here; registered connection custom.telegram-testbot
supplies a surrogate placed raw in the path (URL-quoting breaks egress swap).
No production routing: only the private log chat with the operator.
"""
import argparse
import json
import sys
import urllib.request

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import dynamic_credential_entry, read_json_response


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def call(method, payload=None):
    entry = dynamic_credential_entry("custom.telegram-testbot")
    surrogate = str(entry["surrogate"]).strip()
    url = f"https://api.telegram.org/bot{surrogate}/{method}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as resp:
        return read_json_response(resp)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("updates")
    u.add_argument("--offset", type=int, default=None)
    s = sub.add_parser("send")
    s.add_argument("--chat-id", required=True)
    args = ap.parse_args()

    if args.cmd == "updates":
        payload = {"timeout": 0, "allowed_updates": ["message", "my_chat_member"]}
        if args.offset is not None:
            payload["offset"] = args.offset
        data = call("getUpdates", payload)
        out = []
        for upd in data.get("result") or []:
            msg = upd.get("message") or {}
            chat = msg.get("chat") or {}
            frm = msg.get("from") or {}
            mcm = upd.get("my_chat_member") or {}
            mchat = mcm.get("chat") or {}
            out.append({
                "update_id": upd.get("update_id"),
                "chat_id": chat.get("id") or mchat.get("id"),
                "chat_type": chat.get("type") or mchat.get("type"),
                "chat_title": chat.get("title") or mchat.get("title"),
                "from_id": frm.get("id"),
                "from_name": frm.get("first_name"),
                "text": (msg.get("text") or "")[:200],
                "date": msg.get("date"),
                "my_chat_member_status": (mcm.get("new_chat_member") or {}).get("status"),
            })
        print(json.dumps({"ok": data.get("ok"), "updates": out}, ensure_ascii=False))
        return 0 if data.get("ok") else 1

    text = sys.stdin.read()
    if not text.strip():
        print(json.dumps({"ok": False, "error": "empty text"}))
        return 1
    # Telegram limit 4096 chars; chunk on line boundaries
    chunks, cur = [], ""
    for line in text.splitlines(keepends=True):
        if len(cur) + len(line) > 4000 and cur:
            chunks.append(cur); cur = ""
        cur += line
    if cur:
        chunks.append(cur)
    ids = []
    for chunk in chunks:
        data = call("sendMessage", {
            "chat_id": args.chat_id, "text": chunk,
            "disable_web_page_preview": True,
        })
        if not data.get("ok"):
            print(json.dumps({"ok": False, "sent_ids": ids,
                              "error": data.get("description")}, ensure_ascii=False))
            return 1
        ids.append((data.get("result") or {}).get("message_id"))
    print(json.dumps({"ok": True, "message_ids": ids}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
