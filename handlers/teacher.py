from __future__ import annotations

import asyncio
from aiogram import Router, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext

import db
from states import ChatState
from config import load_config

router = Router()


def kb_teacher_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Мои предметы")],
            [KeyboardButton(text="Мои чаты")],
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


def chats_kb(chats_rows) -> InlineKeyboardMarkup:
    buttons = []
    for c in chats_rows:
        label = f"{c['student_name']} ({c['student_class'] or '-'})"
        buttons.append([InlineKeyboardButton(text=label, callback_data=f"openchat:{c['chat_id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons or [[InlineKeyboardButton(text="(чатов нет)", callback_data="noop")]])


@router.message(F.text == "Мои предметы")
async def teacher_subjects(message: Message) -> None:
    teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, message.from_user.id)
    if not teacher:
        await message.answer("Вы не учитель. Напишите /start")
        return

    if int(teacher["approved"]) == 0:
        await message.answer("Ожидайте подтверждения администратора.")
        return

    subjects = await asyncio.to_thread(db.list_subjects_for_teacher, int(teacher["id"]))
    if not subjects:
        await message.answer("Предметы пока не назначены администратором.", reply_markup=kb_teacher_main())
        return

    text = "Ваши предметы:\n" + "\n".join([f"• {s['name']}" for s in subjects])
    await message.answer(text, reply_markup=kb_teacher_main())


@router.message(F.text == "Мои чаты")
async def teacher_my_chats(message: Message) -> None:
    teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, message.from_user.id)
    if not teacher:
        await message.answer("Вы не учитель. Напишите /start")
        return

    if int(teacher["approved"]) == 0:
        await message.answer("Ожидайте подтверждения администратора.")
        return

    chats = await asyncio.to_thread(db.list_chats_for_teacher, int(teacher["id"]))
    await message.answer("Ваши чаты:", reply_markup=chats_kb(chats))


@router.callback_query(F.data.startswith("openchat:"))
async def open_teacher_chat_teacher(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, call.from_user.id)
    if not teacher:
        await call.message.answer("Напишите /start")
        return

    if int(teacher["approved"]) == 0:
        await call.message.answer("Ожидайте подтверждения администратора.")
        return

    chat_id = int(call.data.split(":", 1)[1])
    chat = await asyncio.to_thread(db.get_chat, chat_id)
    if not chat or int(chat["teacher_id"]) != int(teacher["id"]):
        await call.message.answer("Нет доступа к этому чату.")
        return

    await state.set_state(ChatState.active)
    await state.update_data(kind="teacher", chat_id=chat_id, partner_tg_id=int(chat["student_tg_id"]))

    await call.message.answer(
        f"Открыт чат ✅\n"
        f"Ученик: {chat['student_name']} ({chat['student_class'] or '-'})\n\n"
        f"Пишите сообщение. Для выхода: /exit",
        reply_markup=kb_teacher_main(),
    )


@router.message(F.text == "Связаться с администрацией")
async def teacher_contact_admin(message: Message, state: FSMContext) -> None:
    cfg = load_config()
    if not cfg.admin_tg_ids:
        await message.answer("Администратор не настроен. Укажите ADMIN_TG_IDS в .env")
        return

    user = await asyncio.to_thread(db.get_user_by_tg_id, message.from_user.id)
    if not user:
        await message.answer("Сначала зарегистрируйтесь через /start")
        return

    admin_chat_id = await asyncio.to_thread(db.get_or_create_admin_chat, int(user["id"]))
    await state.set_state(ChatState.active)
    await state.update_data(kind="admin", admin_chat_id=admin_chat_id, partner_tg_ids=list(cfg.admin_tg_ids))

    await message.answer(
        "Чат с администрацией начат ✅\n"
        "Опишите ваш вопрос одним сообщением.\n\n"
        "Для выхода: /exit",
        reply_markup=kb_teacher_main(),
    )
