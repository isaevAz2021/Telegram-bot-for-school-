from __future__ import annotations

import asyncio
from aiogram import Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext

from config import load_config
from states import RegisterStudent, RegisterTeacher
import db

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


def kb_teacher_main() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Мои предметы")],
            [KeyboardButton(text="Мои чаты")],
            [KeyboardButton(text="Связаться с администрацией")],
        ],
        resize_keyboard=True,
    )


def kb_request_contact() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 Отправить контакт", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


@router.message(F.text == "Я ученик / родитель")
async def choose_student(message: Message, state: FSMContext) -> None:
    tg_id = message.from_user.id
    user = await asyncio.to_thread(db.get_user_by_tg_id, tg_id)
    if user:
        await message.answer("Вы уже зарегистрированы.", reply_markup=kb_student_main())
        return

    await state.set_state(RegisterStudent.full_name)
    await message.answer("Введите ФИО (например: Иванов Иван Иванович):", reply_markup=ReplyKeyboardRemove())


@router.message(RegisterStudent.full_name, F.text)
async def student_full_name(message: Message, state: FSMContext) -> None:
    full_name = (message.text or "").strip()
    if len(full_name) < 5:
        await message.answer("Слишком коротко. Введите ФИО ещё раз:")
        return

    await state.update_data(full_name=full_name)
    await state.set_state(RegisterStudent.class_name)
    await message.answer("Введите класс (например: 7А или 10Б):")


@router.message(RegisterStudent.class_name, F.text)
async def student_class_name(message: Message, state: FSMContext) -> None:
    class_name = (message.text or "").strip()
    if not class_name:
        await message.answer("Класс не должен быть пустым. Введите ещё раз:")
        return

    await state.update_data(class_name=class_name)
    await state.set_state(RegisterStudent.contact)
    await message.answer(
        "Отправьте ваш номер телефона через кнопку «📱 Отправить контакт»:",
        reply_markup=kb_request_contact(),
    )


@router.message(RegisterStudent.contact, F.contact)
async def student_contact(message: Message, state: FSMContext) -> None:
    if not message.contact or message.contact.user_id != message.from_user.id:
        await message.answer("Нужно отправить контакт именно вашего аккаунта. Нажмите кнопку «📱 Отправить контакт».")
        return

    phone = (message.contact.phone_number or "").strip()
    if not phone:
        await message.answer("Не удалось получить номер. Нажмите кнопку «📱 Отправить контакт».")
        return

    data = await state.get_data()
    tg_id = message.from_user.id
    username = message.from_user.username

    try:
        await asyncio.to_thread(
            db.create_student,
            tg_id,
            data["full_name"],
            data["class_name"],
            username,
            phone,
        )
    except Exception:
        await message.answer("Ошибка регистрации (возможно, вы уже зарегистрированы). Напишите /start")
        await state.clear()
        return

    await state.clear()
    await message.answer("Регистрация завершена ✅", reply_markup=kb_student_main())


@router.message(F.text == "Я учитель")
async def choose_teacher(message: Message, state: FSMContext) -> None:
    tg_id = message.from_user.id
    user = await asyncio.to_thread(db.get_user_by_tg_id, tg_id)
    if user:
        teacher = await asyncio.to_thread(db.get_teacher_by_tg_id, tg_id)
        if teacher and int(teacher["approved"]) == 0:
            await message.answer("Вы уже зарегистрированы.\nОжидайте подтверждения администратора.")
            return
        await message.answer("Вы уже зарегистрированы.", reply_markup=kb_teacher_main())
        return

    await state.set_state(RegisterTeacher.full_name)
    await message.answer("Введите ФИО (например: Петров Пётр Петрович):", reply_markup=ReplyKeyboardRemove())


@router.message(RegisterTeacher.full_name, F.text)
async def teacher_full_name(message: Message, state: FSMContext) -> None:
    full_name = (message.text or "").strip()
    if len(full_name) < 5:
        await message.answer("Слишком коротко. Введите ФИО ещё раз:")
        return

    await state.update_data(full_name=full_name)
    await state.set_state(RegisterTeacher.contact)
    await message.answer(
        "Отправьте ваш номер телефона через кнопку «📱 Отправить контакт»:",
        reply_markup=kb_request_contact(),
    )


@router.message(RegisterTeacher.contact, F.contact)
async def teacher_contact(message: Message, state: FSMContext) -> None:
    if not message.contact or message.contact.user_id != message.from_user.id:
        await message.answer("Нужно отправить контакт именно вашего аккаунта. Нажмите кнопку «📱 Отправить контакт».")
        return

    phone = (message.contact.phone_number or "").strip()
    if not phone:
        await message.answer("Не удалось получить номер. Нажмите кнопку «📱 Отправить контакт».")
        return

    await state.update_data(phone=phone)
    await state.set_state(RegisterTeacher.secret)
    await message.answer("Введите секретный код учителя:", reply_markup=ReplyKeyboardRemove())


@router.message(RegisterTeacher.secret, F.text)
async def teacher_secret(message: Message, state: FSMContext) -> None:
    cfg = load_config()
    secret = (message.text or "").strip()

    if secret != cfg.teacher_secret:
        await message.answer("Неверный код. Попробуйте ещё раз:")
        return

    data = await state.get_data()
    tg_id = message.from_user.id
    username = message.from_user.username
    phone = data.get("phone", "")

    try:
        await asyncio.to_thread(db.create_teacher_user, tg_id, data["full_name"], username, phone)
    except Exception:
        await message.answer("Ошибка регистрации (возможно, вы уже зарегистрированы). Напишите /start")
        await state.clear()
        return

    await state.clear()
    await message.answer("Заявка учителя создана ✅\nОжидайте подтверждения администратора.")
