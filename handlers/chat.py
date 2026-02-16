from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.context import FSMContext

import db
from states import ChatState
from config import load_config

router = Router()


def _fmt_user_contacts(username: str | None, phone: str | None) -> str:
    parts = []
    if username:
        parts.append(f"@{username}")
    if phone:
        parts.append(f"📱 {phone}")
    return " | ".join(parts) if parts else "—"


def reply_teacher_button(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Ответить", callback_data=f"openchat:{chat_id}")]])


def reply_admin_button(admin_chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Ответить", callback_data=f"admchat:{admin_chat_id}")]])


@router.message(Command("exit"))
async def exit_chat(message: Message, state: FSMContext) -> None:
    cur = await state.get_state()
    if cur != ChatState.active:
        await message.answer("Вы не в чате.")
        return
    await state.clear()
    await message.answer("Вы вышли из чата. Напишите /start для меню.")


@router.callback_query(F.data.startswith("admchat:"))
async def open_admin_chat_for_admin(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    cfg = load_config()
    if call.from_user.id not in cfg.admin_tg_ids:
        await call.message.answer("Нет доступа.")
        return

    admin_chat_id = int(call.data.split(":", 1)[1])
    chat = await asyncio.to_thread(db.get_admin_chat, admin_chat_id)
    if not chat:
        await call.message.answer("Обращение не найдено.")
        return

    await state.set_state(ChatState.active)
    await state.update_data(kind="admin", admin_chat_id=admin_chat_id, partner_tg_id=int(chat["user_tg_id"]))

    info = _fmt_user_contacts(chat["user_username"], chat["user_phone"])
    await call.message.answer(
        f"Открыт чат с пользователем ✅\n"
        f"{chat['user_full_name']} ({chat['user_class'] or '-'})\n"
        f"Контакты: {info}\n\n"
        f"Пишите сообщение. Для выхода: /exit"
    )


@router.message(ChatState.active, F.text)
async def relay_message(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    kind = data.get("kind", "teacher")
    ts = datetime.now(timezone.utc).isoformat()
    text = (message.text or "").strip()
    if not text:
        return

    cfg = load_config()

    # ---------- ADMIN CHAT ----------
    if kind == "admin":
        # если пишет админ -> partner_tg_id (конкретный пользователь)
        # если пишет пользователь -> partner_tg_ids (список админов)
        if message.from_user.id in cfg.admin_tg_ids:
            admin_chat_id = int(data.get("admin_chat_id", 0))
            partner_tg_id = int(data.get("partner_tg_id", 0))
            if not admin_chat_id or not partner_tg_id:
                await message.answer("Ошибка состояния чата. /start")
                await state.clear()
                return

            chat = await asyncio.to_thread(db.get_admin_chat, admin_chat_id)
            if not chat:
                await message.answer("Чат не найден.")
                await state.clear()
                return

            await asyncio.to_thread(db.add_admin_message, admin_chat_id, "admin", text, ts)

            await message.bot.send_message(
                chat_id=partner_tg_id,
                text=f"🛠️ Ответ администрации:\n\n{text}\n\n(Для выхода из чата: /exit)",
            )
            await message.answer("✅ Отправлено")
            return

        # пишет обычный пользователь
        user = await asyncio.to_thread(db.get_user_by_tg_id, message.from_user.id)
        if not user:
            await message.answer("Сначала зарегистрируйтесь через /start")
            await state.clear()
            return

        admin_chat_id = int(data.get("admin_chat_id", 0))
        partner_tg_ids = data.get("partner_tg_ids", [])
        if not admin_chat_id or not partner_tg_ids:
            await message.answer("Администратор не настроен.")
            await state.clear()
            return

        chat = await asyncio.to_thread(db.get_admin_chat, admin_chat_id)
        if not chat:
            await message.answer("Чат не найден.")
            await state.clear()
            return

        await asyncio.to_thread(db.add_admin_message, admin_chat_id, "user", text, ts)

        contacts = _fmt_user_contacts(user["username"], user["phone"])
        header = (
            "📩 Обращение в администрацию\n"
            f"От: {user['full_name']} ({user['class'] or '-'})\n"
            f"Контакты: {contacts}\n"
            f"tg_id: {user['tg_id']}"
        )

        for admin_id in partner_tg_ids:
            try:
                await message.bot.send_message(
                    chat_id=int(admin_id),
                    text=f"{header}\n\n{text}\n\n(Для выхода из чата: /exit)",
                    reply_markup=reply_admin_button(admin_chat_id),
                )
            except Exception:
                pass

        await message.answer("✅ Отправлено администрации")
        return

    # ---------- TEACHER CHAT ----------
    chat_id = int(data.get("chat_id", 0))
    partner_tg_id = int(data.get("partner_tg_id", 0))
    if not chat_id or not partner_tg_id:
        await message.answer("Ошибка состояния чата. /start")
        await state.clear()
        return

    user = await asyncio.to_thread(db.get_user_by_tg_id, message.from_user.id)
    if not user:
        await message.answer("Напишите /start")
        await state.clear()
        return

    chat = await asyncio.to_thread(db.get_chat, chat_id)
    if not chat:
        await message.answer("Чат не найден.")
        await state.clear()
        return

    role = user["role"]  # 'student' or 'teacher'

    # доступ
    if role == "student" and int(chat["student_id"]) != int(user["id"]):
        await message.answer("Нет доступа к этому чату.")
        await state.clear()
        return

    if role == "teacher":
        teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, message.from_user.id)
        if not teacher:
            await message.answer("Вы не учитель. /start")
            await state.clear()
            return
        if int(teacher["approved"]) == 0:
            await message.answer("Ожидайте подтверждения администратора.")
            return
        if int(chat["teacher_id"]) != int(teacher["id"]):
            await message.answer("Нет доступа к этому чату.")
            await state.clear()
            return

    await asyncio.to_thread(db.add_message, chat_id, role, text, ts)

    # header с телефоном + username
    if role == "student":
        contacts = _fmt_user_contacts(chat["student_username"], chat["student_phone"])
        header = f"💬 Сообщение от ученика {chat['student_name']} ({chat['student_class'] or '-'})\nКонтакты: {contacts}"
    else:
        header = f"💬 Сообщение от учителя {chat['teacher_name']}"

    try:
        await message.bot.send_message(
            chat_id=partner_tg_id,
            text=f"{header}\n\n{text}\n\n(Для выхода из чата: /exit)",
            reply_markup=reply_teacher_button(chat_id),
        )
    except Exception:
        await message.answer("Не удалось доставить сообщение (возможно, пользователь заблокировал бота).")
        return

    await message.answer("✅ Отправлено")


@router.callback_query(F.data.startswith("openchat:"))
async def open_teacher_chat_from_button(call: CallbackQuery, state: FSMContext) -> None:
    # это нужно, чтобы "Ответить" работало и у учителя, и у ученика
    await call.answer()
    user = await asyncio.to_thread(db.get_user_by_tg_id, call.from_user.id)
    if not user:
        await call.message.answer("Напишите /start")
        return

    chat_id = int(call.data.split(":", 1)[1])
    chat = await asyncio.to_thread(db.get_chat, chat_id)
    if not chat:
        await call.message.answer("Чат не найден.")
        return

    if user["role"] == "student":
        if int(chat["student_id"]) != int(user["id"]):
            await call.message.answer("Нет доступа.")
            return
        partner_tg_id = int(chat["teacher_tg_id"])
        title = f"Учитель: {chat['teacher_name']}"
    else:
        teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, call.from_user.id)
        if not teacher or int(teacher["approved"]) == 0:
            await call.message.answer("Ожидайте подтверждения администратора.")
            return
        if int(chat["teacher_id"]) != int(teacher["id"]):
            await call.message.answer("Нет доступа.")
            return
        partner_tg_id = int(chat["student_tg_id"])
        contacts = _fmt_user_contacts(chat["student_username"], chat["student_phone"])
        title = f"Ученик: {chat['student_name']} ({chat['student_class'] or '-'})\nКонтакты: {contacts}"

    await state.set_state(ChatState.active)
    await state.update_data(kind="teacher", chat_id=chat_id, partner_tg_id=partner_tg_id)
    await call.message.answer(f"Открыт чат ✅\n{title}\n\nПишите сообщение. Для выхода: /exit")


@router.message(ChatState.active)
async def non_text_in_chat(message: Message) -> None:
    await message.answer("Пока поддерживаются только текстовые сообщения. Для выхода: /exit")
