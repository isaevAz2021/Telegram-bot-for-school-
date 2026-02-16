from __future__ import annotations

import asyncio
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

import db
from config import load_config

router = Router()


def kb_start() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Я ученик / родитель")],
            [KeyboardButton(text="Я учитель")],
        ],
        resize_keyboard=True,
    )


def kb_student_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Выбрать предмет")],
            [KeyboardButton(text="Мои чаты")],
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


def kb_teacher_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Мои предметы")],
            [KeyboardButton(text="Мои чаты")],
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


def kb_admin_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    cfg = load_config()
    tg_id = message.from_user.id

    if tg_id in cfg.admin_tg_ids:
        await message.answer("Вы вошли как администратор (Telegram). Ожидайте обращений от пользователей.", reply_markup=kb_admin_main())
        return

    user = await asyncio.to_thread(db.get_user_by_tg_id, tg_id)

    if user:
        if user["role"] == "teacher":
            teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, tg_id)
            if teacher and int(teacher["approved"]) == 0:
                await message.answer("Вы уже зарегистрированы.\nОжидайте подтверждения администратора.")
                return
            await message.answer("Вы уже зарегистрированы.", reply_markup=kb_teacher_main())
            return

        await message.answer("Вы уже зарегистрированы.", reply_markup=kb_student_main())
        return

    await message.answer("Добро пожаловать! Выберите роль для регистрации:", reply_markup=kb_start())
