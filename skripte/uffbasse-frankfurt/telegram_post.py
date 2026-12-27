#!/usr/bin/env python3
"""Post Uffbasse sightings to Klaus's Telegram group via @Uffbasse_bot.

Prepared 2026-12-11, before the bot token was connected. The token must
live in the registered custom connector (expected name: custom.telegram,
host api.telegram.org, API key in the URL path segment, because the Bot
API is https://api.telegram.org/bot<token>/<method>). Never put the raw
token in this file, in arguments, or in logs.

Usage once connected:
  python3 telegram_post.py get-me
  python3 telegram_post.py chats            # find the group chat_id
  python3 telegram_post.py send-message --chat-id <id> --text "..."
  python3 telegram_post.py send-photo --chat-id <id> --photo <jpg> --caption "..."
  python3 telegram_post.py send-message --chat-id <id> --text "..." [--reply-to <message_id>]
  python3 telegram_post.py updates --offset <n>   # incl. voice_file_id/from_name
  python3 telegram_post.py download-voice --file-id <id> --out <file.ogg>

Group chat_id discovery: after Klaus adds @Uffbasse_bot to the group
"📸 ! ＵＦＦＢＡＳＳＥ ! 📸", `chats` reads getUpdates and lists every
chat the bot has seen (my_chat_member / message updates). Store the
verified group chat_id in the Uffbasse state file, then wire this script
into the monitor and DM jobs so every published @uffbasse.069 sighting
also goes to Telegram (same image, same caption, 60-minute rule shared).
Telegram captions are capped at 1024 characters; ours are far shorter.
Group rules: only Blitzer/Kontrollen, no comments, no thanks - so no
welcome/test chatter beyond one agreed test sighting.
"""
import argparse
import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import read_json_response, url_with_surrogate_path_segment

CREDENTIAL = "custom.telegram"
HOST = "api.telegram.org"

# Klaus, 27.12.2026 00:41 CET: Nachrichten im internen ukrainischen
# Kanal immer mit passender Länderflagge des Meldungslandes versehen
# (ukrainisch, kein Uffbasse-Branding/Links/Cross-Promo). Die Chat-ID
# steht nur im privaten State bzw. in der Umgebung, nie im Code.
_COUNTRY_FLAGS = [
    ("🇩🇪", r"німеччин|deutschland|germany|bundesrepublik"),
    ("🇦🇹", r"австрі|österreich|oesterreich|austria|asfinag|öamtc|oeamtc"),
    ("🇨🇭", r"швейцарі|schweiz|switzerland|suisse|svizzera"),
    ("🇵🇱", r"польщ|polen|poland|polska"),
    ("🇨🇿", r"чехі|tschechien|czech|česko|cesko"),
    ("🇳🇱", r"нідерланд|niederlande|netherlands|nederland"),
    ("🇧🇪", r"бельгі|belgien|belgium|belgië|belgie|belgique"),
    ("🇮🇹", r"італі|italien|italy|italia|südtirol|suedtirol"),
    ("🇺🇦", r"україн|ukraine|ukraina"),
    ("🇭🇺", r"угорщин|ungarn|hungary|magyar"),
    ("🇸🇰", r"словаччин|slowakei|slovakia|slovensko"),
    ("🇫🇷", r"франці|frankreich|france"),
    ("🇱🇺", r"люксембург|luxemburg|luxembourg"),
]
_ALL_FLAGS = [flag for flag, _ in _COUNTRY_FLAGS]


def _ukraine_chat_id() -> str | None:
    env = os.environ.get("UFFBASSE_UKRAINE_CHAT_ID", "").strip()
    if env:
        return env
    state = (Path.home() / "workspace/goals/"
             "mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/"
             "state.json")
    try:
        data = json.loads(state.read_text())
        chat_id = (data.get("telegram_ukraine_autobahn") or {}).get("chat_id")
        return str(chat_id) if chat_id else None
    except (OSError, ValueError):
        return None


def ensure_ukraine_country_flag(chat_id: str, text: str) -> str:
    """Safety net: flag every post to the internal Ukrainian channel.

    The monitor puts the flag at the start of each report block; this
    only prepends the inferred flag(s) when the text has none at all,
    so correctly flagged collectives stay untouched. Country is read
    from explicit country words/hashtags (Ukrainian/German/English);
    with no country named, the channel's German-autobahn scope applies.
    """
    if not text or str(chat_id) != _ukraine_chat_id():
        return text
    if any(flag in text for flag in _ALL_FLAGS):
        return text
    lowered = text.lower()
    flags = [flag for flag, pattern in _COUNTRY_FLAGS
             if re.search(pattern, lowered)]
    if not flags:
        flags = ["🇩🇪"]
    return " ".join(flags) + " " + text


AUTOBAHNBLITZER_CHATS = {"-1001385426530", "-1001313009281", "-1001316443140"}  # + Blitzer.Europa


def ensure_autobahn_foreign_flag(chat_id: str, text: str) -> str:
    """Klaus 27.12.2026: auslaendische Meldungen im Autobahnblitzer
    (Kanal + Gruppe) immer mit Laenderflagge. Nur ergaenzen, wenn ein
    fremdes Land eindeutig im Text steht und noch keine Flagge da ist;
    deutsche Meldungen bleiben ohne Flagge."""
    if not text or str(chat_id) not in AUTOBAHNBLITZER_CHATS:
        return text
    if any(flag in text for flag in _ALL_FLAGS):
        return text
    lowered = text.lower()
    flags = [flag for flag, pattern in _COUNTRY_FLAGS
             if flag != "🇩🇪" and re.search(pattern, lowered)]
    if not flags and re.search(r"\b(a12|inntal|brenner|tauern|asfinag|innsbruck|salzburg|wien|graz|klagenfurt|linz)\b", lowered):
        flags = ["🇦🇹"]  # A12 Inntal u.a. oesterreichische Fernstrassen
    if not flags:
        return text
    return " ".join(flags) + " " + text


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def api_url(method: str) -> str:
    # NOTE: url_with_surrogate_path_segment URL-quotes the surrogate
    # (hsurr%3A...), which breaks the egress swap for this placement and
    # Telegram answers 404. Verified 2026-12-11: the raw surrogate works.
    from dynamic_credentials import dynamic_credential_entry

    entry = dynamic_credential_entry(CREDENTIAL)
    surrogate = str(entry["surrogate"]).strip()
    return f"https://{HOST}/bot{surrogate}/{method}"


def call(method: str, payload: dict | None = None) -> dict:
    if payload and method in ("sendMessage", "editMessageText") and payload.get("text"):
        payload = dict(payload)
        payload["text"] = ensure_autobahn_foreign_flag(
            str(payload.get("chat_id", "")), payload["text"])
        from shortlink import shorten_text
        payload["text"] = shorten_text(payload["text"])
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        api_url(method),
        data=data,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
            return read_json_response(response)
    except urllib.error.HTTPError as error:
        try:
            return json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {"ok": False, "error_code": error.code,
                    "description": error.reason}


def send_photo(chat_id: str, photo: Path, caption: str) -> dict:
    caption = ensure_autobahn_foreign_flag(chat_id, ensure_ukraine_country_flag(chat_id, caption))
    if len(caption) > 1024:
        raise SystemExit(
            f"caption too long: {len(caption)} chars (Telegram photo caption max 1024). "
            "Shorten the caption (keep link lines complete) or send the full text "
            "with send-message instead; never truncate silently."
        )
    boundary = uuid.uuid4().hex
    mime = mimetypes.guess_type(photo.name)[0] or "image/jpeg"
    parts = []
    for name, value in (("chat_id", chat_id), ("caption", caption)):
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
        )
    parts.append(
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; "
            f"filename=\"{photo.name}\"\r\nContent-Type: {mime}\r\n\r\n"
        ).encode()
        + photo.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    request = urllib.request.Request(
        api_url("sendPhoto"),
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
        return read_json_response(response)


def set_chat_photo(chat_id: str, photo: Path) -> dict:
    boundary = uuid.uuid4().hex
    mime = mimetypes.guess_type(photo.name)[0] or "image/jpeg"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; "
        f"filename=\"{photo.name}\"\r\nContent-Type: {mime}\r\n\r\n"
    ).encode() + photo.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        api_url("setChatPhoto"), data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
        return read_json_response(response)


def set_my_profile_photo(photo: Path) -> dict:
    """Set @Uffbasse_bot's own profile photo (Bot API setMyProfilePhoto).

    Static profile photos must be a fresh JPG upload referenced with
    attach:// from an InputProfilePhotoStatic JSON object; the multipart
    file field name must differ from the ``photo`` parameter name.
    """
    boundary = uuid.uuid4().hex
    if photo.suffix.lower() == ".mp4":
        photo_json = json.dumps({"type": "animated", "animation": "attach://profile_photo", "main_frame_timestamp": 0.0})
        content_type = "video/mp4"
    else:
        photo_json = json.dumps({"type": "static", "photo": "attach://profile_photo"})
        content_type = "image/jpeg"
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"\r\n\r\n"
        f"{photo_json}\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"profile_photo\"; "
        f"filename=\"{photo.name}\"\r\nContent-Type: {content_type}\r\n\r\n"
    ).encode() + photo.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        api_url("setMyProfilePhoto"), data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
            return read_json_response(response)
    except urllib.error.HTTPError as error:
        try:
            return json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {"ok": False, "error_code": error.code,
                    "description": error.reason}


ALLOWED_UPDATES = ["message", "edited_message", "poll", "channel_post",
                   "my_chat_member", "chat_member", "callback_query"]


def fetch_raw_updates(offset: int, limit: int = 100) -> list:
    payload = {"allowed_updates": ALLOWED_UPDATES, "timeout": 0,
               "limit": limit}
    if offset:
        payload["offset"] = offset
    result = call("getUpdates", payload)
    if not result.get("ok"):
        raise RuntimeError(f"getUpdates failed: {result.get('description')}")
    return result.get("result", [])


def get_updates(offset: int) -> dict:
    return parse_updates(fetch_raw_updates(offset), offset)


def parse_updates(updates: list, offset: int = 0) -> dict:
    messages = []
    callbacks = []
    polls = []
    joins = []
    leaves = []
    chats = {}
    for update in updates:
        for key in ("message", "channel_post", "my_chat_member"):
            chat = (update.get(key) or {}).get("chat")
            if chat:
                chats[chat["id"]] = {
                    "id": chat["id"],
                    "type": chat.get("type"),
                    "title": chat.get("title") or chat.get("username"),
                    "username": chat.get("username"),
                    "update_id": update.get("update_id"),
                    "via": key,
                }
        cb = update.get("callback_query") or {}
        if cb:
            cb_msg = cb.get("message") or {}
            callbacks.append({
                "update_id": update.get("update_id"),
                "callback_id": cb.get("id"),
                "data": cb.get("data") or "",
                "from_id": (cb.get("from") or {}).get("id"),
                "from_username": (cb.get("from") or {}).get("username"),
                "chat_id": (cb_msg.get("chat") or {}).get("id"),
                "chat_title": (cb_msg.get("chat") or {}).get("title"),
                "message_id": cb_msg.get("message_id"),
                "message_text": cb_msg.get("text") or cb_msg.get("caption") or "",
            })
        poll = update.get("poll")
        if poll:
            polls.append({
                "update_id": update.get("update_id"),
                "poll_id": poll.get("id"),
                "question": poll.get("question"),
                "total_voter_count": poll.get("total_voter_count"),
                "is_closed": poll.get("is_closed"),
                "options": [
                    {"text": o.get("text"), "voter_count": o.get("voter_count")}
                    for o in poll.get("options") or []
                ],
            })
        chat_member = update.get("chat_member") or {}
        if chat_member:
            old_status = (chat_member.get("old_chat_member") or {}).get("status")
            new_member = chat_member.get("new_chat_member") or {}
            new_status = new_member.get("status")
            user = new_member.get("user") or {}
            if (old_status in ("left", "kicked") and
                    new_status in ("member", "administrator", "creator") and
                    not user.get("is_bot")):
                chat = chat_member.get("chat") or {}
                joins.append({
                    "update_id": update.get("update_id"),
                    "date": chat_member.get("date"),
                    "chat_id": chat.get("id"),
                    "chat_type": chat.get("type"),
                    "chat_title": chat.get("title"),
                    "user_id": user.get("id"),
                    "username": user.get("username"),
                    "first_name": user.get("first_name"),
                    "via": "chat_member",
                })
            if (old_status in ("member", "administrator", "creator", "restricted")
                    and new_status in ("left", "kicked")
                    and not user.get("is_bot")):
                chat = chat_member.get("chat") or {}
                leaves.append({
                    "update_id": update.get("update_id"),
                    "date": chat_member.get("date"),
                    "chat_id": chat.get("id"),
                    "chat_type": chat.get("type"),
                    "chat_title": chat.get("title"),
                    "user_id": user.get("id"),
                    "username": user.get("username"),
                    "first_name": user.get("first_name"),
                    "via": "chat_member",
                    "event": "entfernt" if new_status == "kicked" else "austritt",
                })
        message = (update.get("message") or update.get("edited_message")
                   or update.get("channel_post"))
        is_edited = bool(update.get("edited_message"))
        if not message:
            continue
        for user in message.get("new_chat_members") or []:
            if not user.get("is_bot"):
                chat = message.get("chat") or {}
                joins.append({
                    "update_id": update.get("update_id"),
                    "date": message.get("date"),
                    "chat_id": chat.get("id"),
                    "chat_type": chat.get("type"),
                    "chat_title": chat.get("title"),
                    "user_id": user.get("id"),
                    "username": user.get("username"),
                    "first_name": user.get("first_name"),
                    "via": "new_chat_members",
                })
        left_user = message.get("left_chat_member") or {}
        if left_user and not left_user.get("is_bot"):
            chat = message.get("chat") or {}
            leaves.append({
                "update_id": update.get("update_id"),
                "date": message.get("date"),
                "chat_id": chat.get("id"),
                "chat_type": chat.get("type"),
                "chat_title": chat.get("title"),
                "user_id": left_user.get("id"),
                "username": left_user.get("username"),
                "first_name": left_user.get("first_name"),
                "via": "left_chat_member",
                "event": "austritt",
            })
        sender = message.get("from") or {}
        location = message.get("location") or {}
        venue = message.get("venue") or {}
        photos = message.get("photo") or []
        voice = message.get("voice") or {}
        audio = message.get("audio") or {}
        sender_name = " ".join(
            x for x in (sender.get("first_name"), sender.get("last_name")) if x
        ) or sender.get("username") or ""
        messages.append(
            {
                "update_id": update.get("update_id"),
                "message_id": message.get("message_id"),
                "date": message.get("date"),
                "chat_id": (message.get("chat") or {}).get("id"),
                "chat_type": (message.get("chat") or {}).get("type"),
                "chat_title": (message.get("chat") or {}).get("title"),
                "from_id": sender.get("id"),
                "from_is_bot": bool(sender.get("is_bot")),
                "from_username": sender.get("username"),
                "from_name": sender_name,
                "text": message.get("text") or message.get("caption") or "",
                "photo_file_id": photos[-1].get("file_id") if photos else None,
                "voice_file_id": voice.get("file_id"),
                "voice_duration": voice.get("duration"),
                "audio_file_id": audio.get("file_id"),
                "audio_duration": audio.get("duration"),
                "is_edited": is_edited,
                "edit_date": message.get("edit_date"),
                "location": ({
                    "latitude": location.get("latitude"),
                    "longitude": location.get("longitude"),
                    "live_period": location.get("live_period"),
                    "heading": location.get("heading"),
                    "proximity_alert_radius": location.get(
                        "proximity_alert_radius"),
                } if location else None),
                "venue": ({
                    "title": venue.get("title"),
                    "address": venue.get("address"),
                } if venue else None),
            }
        )
    next_offset = max((u.get("update_id", 0) for u in updates), default=offset - 1) + 1
    return {"ok": True, "messages": messages, "callbacks": callbacks, "polls": polls, "joins": joins, "leaves": leaves,
            "chats": list(chats.values()), "next_offset": next_offset}


def download_file(file_id: str, out: Path) -> dict:
    from dynamic_credentials import dynamic_credential_entry

    result = call("getFile", {"file_id": file_id})
    file_path = (result.get("result") or {}).get("file_path")
    if not file_path:
        return {"ok": False, "error": "getFile returned no file_path", "result": result}
    entry = dynamic_credential_entry(CREDENTIAL)
    surrogate = str(entry["surrogate"]).strip()
    url = f"https://{HOST}/file/bot{surrogate}/{file_path}"
    request = urllib.request.Request(url)
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=60) as response:
        out.write_bytes(response.read())
    return {"ok": True, "file": str(out), "bytes": out.stat().st_size}


# Voice messages (.ogg/Opus) download exactly like photos (getFile).
download_photo = download_file
download_voice = download_file


def list_chats() -> list[dict]:
    result = call("getUpdates", {"allowed_updates": ["message", "my_chat_member",
                                                     "channel_post"]})
    chats = {}
    for update in result.get("result", []):
        for key in ("message", "my_chat_member", "channel_post"):
            chat = (update.get(key) or {}).get("chat")
            if chat:
                chats[chat["id"]] = {
                    "id": chat["id"],
                    "type": chat.get("type"),
                    "title": chat.get("title") or chat.get("username"),
                }
    return list(chats.values())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bot", choices=("uffbasse", "floeckchen"), default="uffbasse",
        help="uffbasse = @Uffbasse_bot (custom.telegram), "
             "floeckchen = @uffbasse069_testbot (custom.telegram-testbot)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("get-me")
    sub.add_parser("get-my-description")
    smd = sub.add_parser("set-my-description")
    smd.add_argument("--description", required=True)
    sub.add_parser("get-my-short-description")
    smsd = sub.add_parser("set-my-short-description")
    smsd.add_argument("--description", required=True)
    smp = sub.add_parser("set-my-profile-photo")
    smp.add_argument("--photo", required=True, type=Path)
    gupp = sub.add_parser("get-user-profile-photos")
    gupp.add_argument("--user-id", required=True, type=int)
    sub.add_parser("chats")
    msg = sub.add_parser("send-message")
    msg.add_argument("--chat-id", required=True)
    msg.add_argument("--text", required=True)
    msg.add_argument("--reply-to", type=int, default=None,
                     help="message_id to reply to (reply_parameters)")
    msg.add_argument("--korrektur-button", action="store_true",
                     help="URL button Korrektur an Flöckchen (Bot-DM)")
    msg.add_argument("--confirm-buttons", action="store_true",
                     help="inline buttons Steht noch / Ist weg (Klaus 27.12.2026)")
    msg.add_argument("--map-query", default=None,
                     help="safe location query; adds OpenStreetMap link line")
    msg.add_argument("--receiver-user-id", type=int, default=None,
                     help="ephemeral message visible only to this user (groups)")
    pic = sub.add_parser("send-photo")
    pic.add_argument("--chat-id", required=True)
    pic.add_argument("--photo", required=True, type=Path)
    pic.add_argument("--caption", default="")
    upd = sub.add_parser("updates")
    upd.add_argument("--offset", type=int, default=0)
    qup = sub.add_parser("queue-updates")
    qup.add_argument("--offset", type=int, default=0)
    qup.add_argument("--queue", type=Path, default=None)
    react = sub.add_parser("react")
    react.add_argument("--chat-id", required=True)
    react.add_argument("--message-id", required=True, type=int)
    react.add_argument("--emoji", default="🙏")
    dl = sub.add_parser("download-photo")
    dl.add_argument("--file-id", required=True)
    dl.add_argument("--out", required=True, type=Path)
    dv = sub.add_parser("download-voice")
    dv.add_argument("--file-id", required=True)
    dv.add_argument("--out", required=True, type=Path)
    gc = sub.add_parser("get-chat")
    gc.add_argument("--chat-id", required=True)
    cm = sub.add_parser("chat-member")
    cm.add_argument("--chat-id", required=True)
    cm.add_argument("--user-id", required=True, type=int)
    sd = sub.add_parser("set-description")
    sd.add_argument("--chat-id", required=True)
    sd.add_argument("--description", required=True)
    st = sub.add_parser("set-title")
    st.add_argument("--chat-id", required=True)
    st.add_argument("--title", required=True)
    sat = sub.add_parser("set-admin-title")
    sat.add_argument("--chat-id", required=True)
    sat.add_argument("--user-id", required=True, type=int)
    sat.add_argument("--title", required=True,
                     help="custom administrator title, max. 16 characters, no emoji")
    dele = sub.add_parser("delete")
    dele.add_argument("--chat-id", required=True)
    dele.add_argument("--message-id", required=True, type=int)
    ban = sub.add_parser("ban-member")
    ban.add_argument("--chat-id", required=True)
    ban.add_argument("--user-id", required=True, type=int)
    ban.add_argument("--revoke-messages", action="store_true",
                     help="delete all messages of the user in this chat")
    unban = sub.add_parser("unban-member")
    unban.add_argument("--chat-id", required=True)
    unban.add_argument("--user-id", required=True, type=int)
    promote = sub.add_parser("promote-member")
    promote.add_argument("--chat-id", required=True)
    promote.add_argument("--user-id", required=True, type=int)
    promote.add_argument("--no-pin", action="store_true",
                         help="can_pin_messages=false")
    promote.add_argument("--full", action="store_true",
                         help="alle sinnvollen Rechte inkl. Info/Topics/Video")
    ed = sub.add_parser("edit-message")
    ed.add_argument("--chat-id", required=True)
    ed.add_argument("--message-id", required=True, type=int)
    ed.add_argument("--text", required=True)
    ec = sub.add_parser("edit-caption")
    ec.add_argument("--chat-id", required=True)
    ec.add_argument("--message-id", required=True, type=int)
    ec.add_argument("--caption", required=True)
    mc = sub.add_parser("member-count")
    mc.add_argument("--chat-id", required=True)
    sp = sub.add_parser("set-permissions")
    sp.add_argument("--chat-id", required=True)
    sm = sub.add_parser("set-slow-mode")
    sm.add_argument("--chat-id", required=True)
    sm.add_argument("--seconds", required=True, type=int)
    pin = sub.add_parser("pin")
    pin.add_argument("--chat-id", required=True)
    pin.add_argument("--message-id", required=True, type=int)
    unpin = sub.add_parser("unpin")
    unpin.add_argument("--chat-id", required=True)
    unpin.add_argument("--message-id", type=int,
                       help="omit to unpin the most recent pinned message")
    ei = sub.add_parser("export-invite")
    ei.add_argument("--chat-id", required=True)
    scp = sub.add_parser("set-chat-photo")
    scp.add_argument("--chat-id", required=True)
    scp.add_argument("--photo", required=True, type=Path)
    poll = sub.add_parser("send-poll")
    poll.add_argument("--chat-id", required=True)
    poll.add_argument("--question", required=True)
    poll.add_argument("--option", action="append", required=True,
                      help="repeat per option (2-10 options, max 100 chars each)")
    poll.add_argument("--multiple", action="store_true",
                      help="allow multiple answers")
    poll.add_argument("--not-anonymous", action="store_true",
                      help="show who voted (default: anonymous)")
    args = parser.parse_args()
    global CREDENTIAL
    CREDENTIAL = ("custom.telegram-testbot" if args.bot == "floeckchen"
                  else "custom.telegram")

    if args.command == "get-me":
        out = call("getMe")
    elif args.command == "get-my-description":
        out = call("getMyDescription")
    elif args.command == "set-my-description":
        if len(args.description) > 512:
            parser.error(f"bot description too long: {len(args.description)} chars (Telegram max 512)")
        out = call("setMyDescription", {"description": args.description})
    elif args.command == "get-my-short-description":
        out = call("getMyShortDescription")
    elif args.command == "set-my-short-description":
        if len(args.description) > 120:
            parser.error(f"bot short description too long: {len(args.description)} chars (Telegram max 120)")
        out = call("setMyShortDescription", {"short_description": args.description})
    elif args.command == "set-my-profile-photo":
        if not args.photo.is_file():
            parser.error(f"photo not found: {args.photo}")
        out = set_my_profile_photo(args.photo)
    elif args.command == "get-user-profile-photos":
        out = call("getUserProfilePhotos", {"user_id": args.user_id, "limit": 5})
    elif args.command == "chats":
        out = {"ok": True, "chats": list_chats()}
    elif args.command == "updates":
        out = get_updates(args.offset)
    elif args.command == "queue-updates":
        queue = args.queue or (Path.home() / "workspace/goals/"
            "mehr-buchungen-f-r-meinen-fahrdienst/hidden_files/uffbasse/"
            "telegram-updates-queue.jsonl")
        raw, seen_ids = [], set()
        if queue.exists():
            for line in queue.read_text().splitlines():
                if not line.strip():
                    continue
                u = json.loads(line)
                uid = u.get("update_id", 0)
                if uid >= args.offset and uid not in seen_ids:
                    seen_ids.add(uid)
                    raw.append(u)
        raw.sort(key=lambda u: u.get("update_id", 0))
        out = parse_updates(raw, args.offset)
        out["source"] = "queue"
    elif args.command == "react":
        out = call("setMessageReaction", {
            "chat_id": args.chat_id, "message_id": args.message_id,
            "reaction": [{"type": "emoji", "emoji": args.emoji}]})
    elif args.command in ("download-photo", "download-voice"):
        out = download_file(args.file_id, args.out)
    elif args.command == "get-chat":
        out = call("getChat", {"chat_id": args.chat_id})
    elif args.command == "chat-member":
        out = call("getChatMember", {"chat_id": args.chat_id, "user_id": args.user_id})
    elif args.command == "set-description":
        # Klaus 16.12.2026: Beschreibung max. 255 Zeichen, Botname muss
        # vollständig sichtbar bleiben. Nie still abschneiden (das hat
        # @Uffbasse_bot am Ende gekappt) – zu langen Text ablehnen.
        if len(args.description) > 255:
            parser.error(
                f"description too long: {len(args.description)} chars "
                "(Telegram max 255). Shorten it, keep @Uffbasse_bot "
                "complete at the end; never truncate silently."
            )
        out = call("setChatDescription", {"chat_id": args.chat_id, "description": args.description})
    elif args.command == "set-title":
        out = call("setChatTitle", {"chat_id": args.chat_id, "title": args.title[:128]})
    elif args.command == "set-admin-title":
        if len(args.title) > 16:
            parser.error("custom administrator title must be at most 16 characters")
        out = call("setChatAdministratorCustomTitle", {
            "chat_id": args.chat_id,
            "user_id": args.user_id,
            "custom_title": args.title,
        })
    elif args.command == "delete":
        out = call("deleteMessage", {"chat_id": args.chat_id, "message_id": args.message_id})
    elif args.command == "ban-member":
        out = call("banChatMember", {
            "chat_id": args.chat_id, "user_id": args.user_id,
            "revoke_messages": bool(args.revoke_messages)})
    elif args.command == "unban-member":
        out = call("unbanChatMember", {
            "chat_id": args.chat_id, "user_id": args.user_id,
            "only_if_banned": True})
    elif args.command == "promote-member":
        # Sinnvolle Admin-Rechte ohne Owner-/Promote-Rechte.
        out = call("promoteChatMember", {
            "chat_id": args.chat_id, "user_id": args.user_id,
            "is_anonymous": False, "can_manage_chat": True,
            "can_change_info": bool(args.full), "can_post_messages": True,
            "can_edit_messages": True, "can_delete_messages": True,
            "can_invite_users": True, "can_restrict_members": True,
            "can_pin_messages": not args.no_pin, "can_promote_members": False,
            "can_manage_video_chats": bool(args.full),
            "can_manage_topics": False})
    elif args.command == "edit-message":
        out = call("editMessageText", {"chat_id": args.chat_id,
            "message_id": args.message_id,
            "text": ensure_autobahn_foreign_flag(args.chat_id, ensure_ukraine_country_flag(args.chat_id, args.text))[:4096]})
    elif args.command == "edit-caption":
        out = call("editMessageCaption", {"chat_id": args.chat_id,
            "message_id": args.message_id,
            "caption": ensure_autobahn_foreign_flag(args.chat_id, ensure_ukraine_country_flag(args.chat_id, args.caption))[:1024]})
    elif args.command == "member-count":
        out = call("getChatMemberCount", {"chat_id": args.chat_id})
    elif args.command == "set-permissions":
        # Spamfrei: Mitglieder duerfen Text/Foto/Sprache (Sichtungen), sonst nichts.
        out = call("setChatPermissions", {"chat_id": args.chat_id, "permissions": {
            "can_send_messages": True, "can_send_photos": True,
            "can_send_voice_notes": True, "can_send_audios": False,
            "can_send_documents": False, "can_send_videos": False,
            "can_send_video_notes": False, "can_send_polls": False,
            "can_send_other_messages": False, "can_add_web_page_previews": False,
            "can_change_info": False, "can_invite_users": False,
            "can_pin_messages": False, "can_manage_topics": False}})
    elif args.command == "set-slow-mode":
        out = call("setChatSlowModeDelay", {"chat_id": args.chat_id, "slow_mode_delay": args.seconds})
    elif args.command == "pin":
        out = call("pinChatMessage", {"chat_id": args.chat_id, "message_id": args.message_id, "disable_notification": True})
    elif args.command == "unpin":
        payload = {"chat_id": args.chat_id}
        if args.message_id:
            payload["message_id"] = args.message_id
        out = call("unpinChatMessage", payload)
    elif args.command == "export-invite":
        out = call("exportChatInviteLink", {"chat_id": args.chat_id})
    elif args.command == "send-poll":
        if not 2 <= len(args.option) <= 10:
            parser.error("send-poll needs 2-10 --option values")
        out = call("sendPoll", {
            "chat_id": args.chat_id,
            "question": args.question[:300],
            "options": [{"text": o[:100]} for o in args.option],
            "is_anonymous": not args.not_anonymous,
            "allows_multiple_answers": args.multiple,
        })
    elif args.command == "set-chat-photo":
        out = set_chat_photo(args.chat_id, args.photo)
    elif args.command == "send-message":
        text = args.text
        if args.map_query:
            from urllib.parse import quote_plus
            text = text.rstrip() + "\n🗺️ Karte: https://www.openstreetmap.org/search?query=" + quote_plus(args.map_query)
        payload = {"chat_id": args.chat_id,
            "text": ensure_autobahn_foreign_flag(args.chat_id, ensure_ukraine_country_flag(args.chat_id, text))[:4096],
            "disable_web_page_preview": False}
        rows = []
        if args.confirm_buttons:
            rows.append([
                {"text": "✅ Steht noch", "callback_data": "confirm:still"},
                {"text": "❌ Ist weg", "callback_data": "confirm:gone"},
            ])
        if args.korrektur_button:
            rows.append([{"text": "💬 Korrektur an Flöckchen",
                          "url": "https://t.me/Uffbasse_bot?start=korrektur"}])
        if rows:
            payload["reply_markup"] = {"inline_keyboard": rows}
        if args.reply_to:
            payload["reply_parameters"] = {"message_id": args.reply_to}
        if args.receiver_user_id:
            payload["ephemeral_message_parameters"] = {
                "receiver_user_id": args.receiver_user_id}
        out = call("sendMessage", payload)
    else:
        if not args.photo.is_file():
            parser.error(f"photo not found: {args.photo}")
        out = send_photo(args.chat_id, args.photo, args.caption)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
