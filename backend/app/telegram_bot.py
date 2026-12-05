"""Telegram channel.

The chat id is kept in process memory only long enough to find a random
session id. It is not written to the database. Message text is not logged.
A link is checked only while the session is on the link-check step, and the
link is not stored.

Run: TELEGRAM_BOT_TOKEN=... python -m app.telegram_bot
from the backend directory. The website runs the same flows without a token.
"""

import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from app.content_loader import draft_banner, load_locales, text
from app.engine import FlowError, action_from_callback, present, reduce
from app.links import assess_link
from app.privacy import audit
from app.repo import create_session, get_active, issue_slip, save_state, to_state, wipe
from services.areas import CANONICAL
from app.speed import clear_speed, one_place
from services.find_channel import chat_search, clear_find, remember_chat, round_point, widen_chat

# chat id -> session id. Not persisted. A restart drops the link on purpose.
_CHATS: dict[int, str] = {}


def remember(db, chat_id: int, lang: str = "am"):
    session_id = _CHATS.get(chat_id)
    row = get_active(db, session_id) if session_id else None
    if row is None:
        row = create_session(db, "telegram", lang)
        _CHATS[chat_id] = row.id
        audit("session_created", channel="telegram", status="ok")
    return row


def reply_for(state, locales) -> tuple[str, InlineKeyboardMarkup | None]:
    shown = present(state)
    strings = locales[state.lang]
    lines = [strings[shown["title_key"]]]
    banner = draft_banner(shown.get("content_id"), state.lang)
    if banner:
        lines.append(banner)
    if shown["view"] == "result":
        lines.append(text(shown["triage"]["summary_content_id"], state.lang))
        lines.append(text("common.uncertainty", state.lang))
        for code in shown["triage"]["reason_codes"]:
            lines.append("• " + strings[f"indicator.{code}"])
    elif shown.get("content_id"):
        lines.append(text(shown["content_id"], state.lang))
    rows = []
    if shown["multi"]:
        picked = set(state.choices.get(shown["choice_key"], []))
        for option in shown["options"]:
            mark = "• " if option["code"] in picked else ""
            rows.append(
                [
                    InlineKeyboardButton(
                        mark + strings[option["label_key"]],
                        callback_data=f"toggle:{shown['choice_key']}:{option['code']}",
                    )
                ]
            )
        rows.append([InlineKeyboardButton(strings["action.continue"], callback_data=f"choose:{shown['choice_key']}:__ok")])
    else:
        for option in shown["options"]:
            action = option["action"]
            if action["type"] == "open":
                data = f"open:{action['flow']}"
            elif action["type"] == "choose":
                data = f"choose:{action['key']}:{action['values'][0]}"
            elif action["type"] == "issue":
                data = "issue"
            else:
                continue
            rows.append([InlineKeyboardButton(strings[option["label_key"]], callback_data=data)])
    if shown["can_back"]:
        rows.append([InlineKeyboardButton(strings["action.back"], callback_data="back")])
    rows.append(
        [
            InlineKeyboardButton(strings["lang.am_short"], callback_data="lang:am"),
            InlineKeyboardButton(strings["lang.ti_short"], callback_data="lang:ti"),
            InlineKeyboardButton(strings["lang.om_short"], callback_data="lang:om"),
            InlineKeyboardButton(strings["lang.en_short"], callback_data="lang:en"),
        ]
    )
    return "\n\n".join(lines), InlineKeyboardMarkup(rows) if rows else None


def apply_bot_action(state, data: str):
    """Callback data is ours, but still checked before it can change state."""
    if data.startswith("choose:") and data.endswith(":__ok"):
        key = data.split(":")[1]
        return reduce(state, {"type": "choose", "key": key, "values": list(state.choices.get(key, []))})
    return reduce(state, action_from_callback(data))


def handle_incoming_text(text_value: str, state) -> tuple[str, object]:
    """Build a reply. The text is not logged and is not written onto the session."""
    locales = load_locales()
    if state.flow == "guardian" and state.step == "link_check":
        result = assess_link(text_value)
        summary = text(result["summary_content_id"], state.lang)
        note = text(result["uncertainty_content_id"], state.lang)
        reasons = [
            locales[state.lang][f"link_reason.{code}"] for code in result["reason_codes"]
        ]
        banner = draft_banner(result["summary_content_id"], state.lang)
        lines = [line for line in (banner, summary, note, *("• " + item for item in reasons)) if line]
        audit("link_checked", channel="telegram", status="ok")
        return "\n\n".join(lines), state
    return locales[state.lang]["telegram.use_menu"], state


def build_application(token: str) -> Application:
    application = (
        Application.builder()
        .token(token)
        .concurrent_updates(False)
        .build()
    )
    application.add_handler(CommandHandler("start", on_start))
    application.add_handler(CommandHandler("menu", on_start))
    application.add_handler(CommandHandler("connect", on_connect))
    application.add_handler(CommandHandler("delete", on_delete))
    application.add_handler(CommandHandler("exit", on_exit))
    application.add_handler(CommandHandler("lang", on_lang))
    application.add_handler(CallbackQueryHandler(on_callback))
    application.add_handler(MessageHandler(filters.LOCATION, on_location))
    # Media is refused and never downloaded. TIRZAH does not accept images or files.
    application.add_handler(
        MessageHandler(
            filters.PHOTO | filters.VIDEO | filters.AUDIO | filters.VOICE | filters.Sticker.ALL | filters.Document.ALL,
            on_media,
        )
    )
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    return application


def _db_session():
    from app.db import SessionLocal, get_engine

    get_engine()
    return SessionLocal()


def _speed_home(strings: dict) -> tuple[str, InlineKeyboardMarkup]:
    text = f"{strings['speed.ask']}\n{strings['speed.quiet']}"
    rows = [
        [InlineKeyboardButton(strings["speed.care"], callback_data="speed:care")],
        [InlineKeyboardButton(strings["speed.online"], callback_data="speed:online")],
        [InlineKeyboardButton(strings["speed.talk"], callback_data="speed:talk")],
    ]
    return text, InlineKeyboardMarkup(rows)


async def on_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        state = to_state(row)
        if state.flow == "home":
            message, keyboard = _speed_home(load_locales()[state.lang])
        else:
            message, keyboard = reply_for(state, load_locales())
        await update.effective_message.reply_text(message, reply_markup=keyboard)
    finally:
        db.close()


async def on_exit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete the service session. This cannot clear Telegram chat history."""
    db = _db_session()
    try:
        chat_id = update.effective_chat.id
        session_id = _CHATS.pop(chat_id, None)
        if session_id:
            wipe(db, session_id)
        clear_find(chat_id=chat_id)
        clear_speed(chat_id)
        audit("session_wiped", channel="telegram", status="ok")
        lang = "am"
        await update.effective_message.reply_text(load_locales()[lang]["telegram.exit"])
    finally:
        db.close()


async def on_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        order = ("am", "ti", "om", "en")
        current = to_state(row).lang
        nxt = order[(order.index(current) + 1) % len(order)] if current in order else "am"
        state = reduce(to_state(row), {"type": "set_lang", "lang": nxt})
        save_state(db, row, state)
        message, keyboard = reply_for(state, load_locales())
        await update.effective_message.reply_text(message, reply_markup=keyboard)
    finally:
        db.close()


async def on_connect(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        text_msg, markup = connect_menu_reply(db, row.lang)
        await update.effective_message.reply_text(text_msg, reply_markup=markup)
    finally:
        db.close()


async def on_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Erase Telegram seeker sessions, Connect conversations, encrypted messages, and resume codes."""
    db = _db_session()
    try:
        from services.connect_auth import wipe_telegram_seeker_data

        tg_user_id = update.effective_user.id if update.effective_user else update.effective_chat.id
        deleted_convs = wipe_telegram_seeker_data(db, tg_user_id)
        chat_id = update.effective_chat.id
        sid = _CHATS.pop(chat_id, None)
        if sid:
            wipe(db, sid)
        clear_find(chat_id=chat_id)
        clear_speed(chat_id)
        await update.effective_message.reply_text(
            f"Deleted your Connect data ({deleted_convs} conversation(s) removed). "
            "Note: TIRZAH cannot erase messages already stored in Telegram chat history."
        )
    finally:
        db.close()


def telegram_seeker_session(db, tg_user_id: int | str) -> tuple[str, str]:
    """Create or resume a hashed-ID SeekerSession without storing Telegram username or phone."""
    from services.connect_auth import issue_seeker_session

    sess, _raw = issue_seeker_session(db, telegram_user_id=tg_user_id, nickname="Telegram Seeker")
    return sess.id, sess.owner_key


def connect_menu_reply(db, lang: str, *, need: str = "", for_minor: bool = False) -> tuple[str, InlineKeyboardMarkup]:
    """Build /connect match listing without putting any contact details in buttons or URLs."""
    from services import connect_v2

    data = connect_v2.list_volunteers(db, need=need or None, for_minor=for_minor)
    vols = data["volunteers"][:5]
    lines = [
        "TIRZAH Connect (Demo data: fictional)",
        connect_v2.HONEST_LIMITATIONS,
        "Choose an approved volunteer to preview or connect:",
    ]
    rows = [
        [
            InlineKeyboardButton(
                f"{v['alias']} ({v['role']})",
                callback_data=f"connect:pick:{v['id']}",
            )
        ]
        for v in vols
    ]
    if not rows:
        lines.append("No approved volunteers available right now. Call 991 for urgent emergency support.")
    return "\n\n".join(lines), InlineKeyboardMarkup(rows)


def connect_callback_reply(
    db,
    *,
    session_id: str,
    data: str,
    web_base_url: str = "",
    telegram_user_id: int | str | None = None,
) -> tuple[str, InlineKeyboardMarkup | None]:
    """Handle Telegram connect:* consent, web chat handoff, and safe Telegram contact delivery."""
    from services import connect_v2

    parts = data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    vol_id = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    base = (web_base_url or os.environ.get("TIRZAH_WEB_URL", "http://127.0.0.1:5173")).rstrip("/")

    if action == "pick" and vol_id:
        vol = next((v for v in connect_v2.list_volunteers(db)["volunteers"] if v["id"] == vol_id), None)
        if vol is None:
            return "That volunteer is currently unavailable.", None
        text_msg = (
            f"{vol['alias']} ({vol['role']})\n"
            f"Languages: {', '.join(vol['languages'])}\n"
            f"{vol['bio']}\n\n"
            f"{connect_v2.HONEST_LIMITATIONS}\n"
            "Tap below to confirm consent before opening chat or requesting Telegram contact."
        )
        markup = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton("Confirm consent & open options", callback_data=f"connect:consent:{vol_id}")],
                [InlineKeyboardButton("Back to matches", callback_data="connect:list")],
            ]
        )
        return text_msg, markup

    if action == "consent" and vol_id:
        try:
            eff_sid = session_id
            eff_owner = session_id
            if telegram_user_id is not None:
                eff_sid, eff_owner = telegram_seeker_session(db, telegram_user_id)
            conv = connect_v2.create_conversation(
                db,
                seeker_session_id=eff_sid,
                owner_key=eff_owner,
                volunteer_id=vol_id,
                seeker_alias="Telegram Seeker",
            )
            req = connect_v2.create_contact_request(
                db,
                seeker_session_id=eff_sid,
                volunteer_id=vol_id,
                preferred_channel="telegram",
                consent_confirmed=True,
            )
        except (LookupError, PermissionError, ValueError):
            return "Unable to open Connect for that volunteer right now.", None

        chat_url = f"{base}/connect/chat/{conv['id']}"
        lines = [
            f"Web chat ready (no phone/contact in URL): {chat_url}",
            "Send /delete anytime to erase your TIRZAH Connect conversations and session.",
            connect_v2.SAFE_DEVICE_NOTE,
        ]
        if req["status"] == "revealed":
            revealed = connect_v2.reveal_contact_details(db, request_id=req["id"], seeker_session_id=eff_sid)
            tg_items = [c["value"] for c in revealed["contacts"] if c["channel"] == "telegram"]
            if tg_items:
                lines.append(f"Shareable Telegram contact: {tg_items[0]}")
        else:
            lines.append("Contact request sent to volunteer desk (waiting for volunteer acceptance).")
        return "\n\n".join(lines), None

    return connect_menu_reply(db, "en")


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data.startswith("connect:"):
        db = _db_session()
        try:
            row = remember(db, update.effective_chat.id)
            tg_uid = update.effective_user.id if update.effective_user else update.effective_chat.id
            msg, markup = connect_callback_reply(
                db, session_id=row.id, data=data, telegram_user_id=tg_uid
            )
            await query.edit_message_text(msg, reply_markup=markup)
        finally:
            db.close()
        return
    if data.startswith("find:"):
        await _on_find(update, data)
        return
    if data.startswith("speed:"):
        await _on_speed(update, data)
        return
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        data = query.data or ""
        if data == "guide:yes":
            from app.guide import grant_from_button

            grant_from_button(db, row.id, "telegram")
            await query.edit_message_text(load_locales()[row.lang]["guide.consent_yes"])
            return
        if data == "guide:menu":
            from app.guide import set_menu_only

            set_menu_only(row.id)
            state = to_state(row)
            message, keyboard = reply_for(state, load_locales())
            await query.edit_message_text(message, reply_markup=keyboard)
            return
        try:
            state = apply_bot_action(to_state(row), data)
        except FlowError:
            audit("flow_rejected", channel="telegram", error="callback")
            return
        if (query.data or "") == "issue":
            issue_slip(db, row, state)
            audit("slip_issued", channel="telegram", status="ok")
        save_state(db, row, state)
        message, keyboard = reply_for(state, load_locales())
        await query.edit_message_text(message, reply_markup=keyboard)
        if state.flow == "services" and state.step == "region":
            strings = load_locales()[state.lang]
            await query.message.reply_text(strings["find.prompt"], reply_markup=_location_keyboard(strings))
    finally:
        db.close()


def _code(name: str) -> str:
    return name.casefold().replace(" ", "_").replace("-", "_")


def _location_keyboard(strings: dict) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton(strings["find.use_location"], request_location=True)],
            [KeyboardButton(strings["find.choose_area"])],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def _area_keyboard(strings: dict) -> InlineKeyboardMarkup:
    rows = []
    for name in CANONICAL:
        rows.append([InlineKeyboardButton(strings.get("sub_city." + _code(name), name), callback_data="find:" + _code(name))])
    return InlineKeyboardMarkup(rows)


def _speed_topics(strings: dict) -> InlineKeyboardMarkup:
    rows = []
    for code in ("photos_threat", "photos_shared", "fake_account", "harassment"):
        rows.append([InlineKeyboardButton(strings[f"speed.{code}"], callback_data=f"speed:topic:{code}")])
    return InlineKeyboardMarkup(rows)


async def _on_speed(update: Update, data: str) -> None:
    code = data.split(":", 1)[1]
    chat_id = update.effective_chat.id
    db = _db_session()
    try:
        row = remember(db, chat_id)
        lang = row.lang
    finally:
        db.close()
    strings = load_locales()[lang]
    if code == "online":
        await update.callback_query.message.reply_text(strings["speed.what"], reply_markup=_speed_topics(strings))
        return
    if code == "more":
        lines = [strings["speed.referral"], strings["speed.expect"], strings["speed.legal_info"], strings["speed.share"]]
        await update.callback_query.message.reply_text("\n".join(lines))
        return
    if code.startswith("topic:"):
        markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(strings["speed.legal_near"], callback_data="speed:legal")]]
        )
        await update.callback_query.message.reply_text(
            f"{strings['banner.draft']}\n{strings['speed.step1']}",
            reply_markup=markup,
        )
        return
    if code == "care":
        remember_chat(chat_id, need="medical")
    elif code in {"talk", "legal"}:
        remember_chat(chat_id, category="legal_aid" if code == "legal" else "counseling")
    else:
        return
    await update.callback_query.message.reply_text(strings["speed.where"], reply_markup=_location_keyboard(strings))


def _reply_markup(result: dict, strings: dict):
    rows = []
    if result.get("next_widen"):
        rows.append([InlineKeyboardButton(strings["search.show_more"], callback_data="find:widen")])
    rows.append([InlineKeyboardButton(strings["speed.more"], callback_data="speed:more")])
    return InlineKeyboardMarkup(rows)


async def _on_find(update: Update, data: str) -> None:
    code = data.split(":", 1)[1]
    chat_id = update.effective_chat.id
    db = _db_session()
    try:
        row = remember(db, chat_id)
        lang = row.lang
    finally:
        db.close()
    strings = load_locales()[lang]
    if code == "areas":
        await update.callback_query.message.reply_text(strings["find.choose_area"], reply_markup=_area_keyboard(strings))
        return
    if code == "widen":
        widen_chat(chat_id)
    else:
        name = next((item for item in CANONICAL if _code(item) == code), "")
        if not name:
            return
        remember_chat(chat_id, sub_city=name)
    db = _db_session()
    try:
        result = chat_search(db, chat_id)
    finally:
        db.close()
    if result is None:
        return
    await update.callback_query.message.reply_text(one_place(result, strings), reply_markup=_reply_markup(result, strings))


async def on_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Round on arrival. The precise reading is not logged and is not stored.
    location = update.message.location
    accuracy = getattr(location, "horizontal_accuracy", None)
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        lang = row.lang
    finally:
        db.close()
    strings = load_locales()[lang]
    if accuracy is not None and accuracy > 3000:
        await update.message.reply_text(strings["search.poor_accuracy"], reply_markup=_location_keyboard(strings))
        return
    lat, lng = round_point(location.latitude, location.longitude)
    remember_chat(update.effective_chat.id, lat=lat, lng=lng)
    db = _db_session()
    try:
        result = chat_search(db, update.effective_chat.id)
    finally:
        db.close()
    if result is None:
        return
    await update.message.reply_text(one_place(result, strings), reply_markup=_reply_markup(result, strings))


async def on_media(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        lang = row.lang
    finally:
        db.close()
    await update.effective_message.reply_text(load_locales()[lang]["error.uploads"])


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # Do not log update.message.text. It may be a link or a personal message.
    incoming = update.message.text or ""
    locales = load_locales()
    if incoming in {locales["am"].get("find.choose_area", ""), locales["en"].get("find.choose_area", "")}:
        db = _db_session()
        try:
            row = remember(db, update.effective_chat.id)
            lang = row.lang
        finally:
            db.close()
        await update.message.reply_text(locales[lang]["find.choose_area"], reply_markup=_area_keyboard(locales[lang]))
        return
    db = _db_session()
    try:
        row = remember(db, update.effective_chat.id)
        state = to_state(row)
        incoming = update.message.text or ""
        if state.flow == "guardian" and state.step == "link_check":
            reply, _state = handle_incoming_text(incoming, state)
            await update.message.reply_text(reply)
            return
        from app.guide import last_kind, reply_for_telegram

        reply, nxt = reply_for_telegram(db, row.id, state, incoming)
        if nxt is not state:
            save_state(db, row, nxt)
        markup = None
        if last_kind(row.id) == "consent":
            strings = load_locales()[state.lang]
            markup = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(strings["guide.consent_yes"], callback_data="guide:yes")],
                    [InlineKeyboardButton(strings["guide.menu"], callback_data="guide:menu")],
                ]
            )
        await update.message.reply_text(reply, reply_markup=markup)
    finally:
        db.close()


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN to run the bot. The website does not need it.")
    from app.db import Base, get_engine

    load_locales(force=True)
    Base.metadata.create_all(get_engine())
    build_application(token).run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
