from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import load_config
from db import init_db

from handlers.start import router as start_router
from handlers.register import router as register_router
from handlers.student import router as student_router
from handlers.teacher import router as teacher_router
from handlers.chat import router as chat_router


async def main() -> None:
    logging.basicConfig(level=logging.INFO)

    cfg = load_config()
    init_db()

    bot = Bot(token=cfg.bot_token)
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(start_router)
    dp.include_router(register_router)
    dp.include_router(student_router)
    dp.include_router(teacher_router)
    dp.include_router(chat_router)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
