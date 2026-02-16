from __future__ import annotations

import asyncio
from aiogram import Router, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext

import db
from states import ChatState
from config import load_config

router = Router()


def kb_student_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Выбрать предмет")],
            [KeyboardButton(text="Мои чаты")],
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


def subjects_kb(subjects_rows) -> InlineKeyboardMarkup:
    buttons = []
    for s in subjects_rows:
        buttons.append([InlineKeyboardButton(text=s["name"], callback_data=f"subj:{s['id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons or [[InlineKeyboardButton(text="(нет предметов)", callback_data="noop")]])


def teachers_kb(teachers_rows, subject_id: int) -> InlineKeyboardMarkup:
    buttons = []
    for t in teachers_rows:
        buttons.append([InlineKeyboardButton(text=t["full_name"], callback_data=f"teach:{subject_id}:{t['teacher_id']}")])
    if not buttons:
        buttons = [[InlineKeyboardButton(text="(нет доступных учителей)", callback_data="noop")]]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def chats_kb(chats_rows) -> InlineKeyboardMarkup:
    buttons = []
    for c in chats_rows:
        buttons.append([InlineKeyboardButton(text=c["teacher_name"], callback_data=f"openchat:{c['chat_id']}")])
    return InlineKeyboardMarkup(inline_keyboard=buttons or [[InlineKeyboardButton(text="(чатов нет)", callback_data="noop")]])


@router.message(F.text == "Выбрать предмет")
async def student_choose_subject(message: Message) -> None:
    user = await asyncio.to_thread(db.get_user_by_tg_id, message.from_user.id)
    if not user or user["role"] != "student":
        await message.answer("Эта команда доступна только ученику/родителю. Напишите /start")
        return

    subjects = await asyncio.to_thread(db.list_subjects)
    await message.answer("Выберите предмет:", reply_markup=subjects_kb(subjects))


@router.callback_query(F.data == "noop")
async def noop_cb(call: CallbackQuery) -> None:
    await call.answer()


@router.callback_query(F.data.startswith("subj:"))
async def subject_selected(call: CallbackQuery) -> None:
    await call.answer()
    user = await asyncio.to_thread(db.get_user_by_tg_id, call.from_user.id)
    if not user or user["role"] != "student":
        await call.message.answer("Недоступно. Напишите /start")
        return

    subject_id = int(call.data.split(":", 1)[1])
    teachers = await asyncio.to_thread(db.list_teachers_for_subject, subject_id)
    await call.message.answer("Выберите учителя:", reply_markup=teachers_kb(teachers, subject_id))


@router.callback_query(F.data.startswith("teach:"))
async def teacher_selected(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await asyncio.to_thread(db.get_user_by_tg_id, call.from_user.id)
    if not user or user["role"] != "student":
        await call.message.answer("Недоступно. Напишите /start")
        return

    parts = call.data.split(":")
    subject_id = int(parts[1])
    teacher_id = int(parts[2])

    chat_id = await asyncio.to_thread(db.get_or_create_chat, int(user["id"]), teacher_id)
    chat = await asyncio.to_thread(db.get_chat, chat_id)

    await state.set_state(ChatState.active)
    await state.update_data(kind="teacher", chat_id=chat_id, partner_tg_id=int(chat["teacher_tg_id"]))

    await call.message.answer(
        f"Чат начат ✅\n"
        f"Учитель: {chat['teacher_name']}\n\n"
        f"Пишите сообщение. Для выхода: /exit",
        reply_markup=kb_student_main()
    )


@router.message(F.text == "Мои чаты")
async def student_my_chats(message: Message) -> None:
    user = await asyncio.to_thread(db.get_user_by_tg_id, message.from_user.id)
    if not user or user["role"] != "student":
        await message.answer("Эта команда доступна только ученику/родителю. Напишите /start")
        return

    chats = await asyncio.to_thread(db.list_chats_for_student, int(user["id"]))
    await message.answer("Ваши чаты:", reply_markup=chats_kb(chats))


@router.callback_query(F.data.startswith("openchat:"))
async def open_teacher_chat_student(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    user = await asyncio.to_thread(db.get_user_by_tg_id, call.from_user.id)
    if not user or user["role"] != "student":
        await call.message.answer("Недоступно. Напишите /start")
        return

    chat_id = int(call.data.split(":", 1)[1])
    chat = await asyncio.to_thread(db.get_chat, chat_id)
    if not chat or int(chat["student_id"]) != int(user["id"]):
        await call.message.answer("Нет доступа к этому чату.")
        return

    await state.set_state(ChatState.active)
    await state.update_data(kind="teacher", chat_id=chat_id, partner_tg_id=int(chat["teacher_tg_id"]))
    await call.message.answer(f"Открыт чат ✅\nУчитель: {chat['teacher_name']}\n\nПишите сообщение. Для выхода: /exit", reply_markup=kb_student_main())


@router.message(F.text == "Связаться с администрацией")
async def contact_admin(message: Message, state: FSMContext) -> None:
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
        reply_markup=kb_student_main(),
    )
