from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    teacher_secret: str
    flask_secret_key: str
    admin_tg_ids: set[int]


def _parse_admin_ids(raw: str) -> set[int]:
    ids: set[int] = set()
    raw = (raw or "").strip()
    if not raw:
        return ids
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            ids.add(int(part))
        except ValueError:
            pass
    return ids


def load_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "").strip()
    teacher_secret = os.getenv("TEACHER_SECRET", "").strip()
    flask_secret_key = os.getenv("FLASK_SECRET_KEY", "dev").strip()
    admin_tg_ids = _parse_admin_ids(os.getenv("ADMIN_TG_IDS", ""))

    if not bot_token:
        raise RuntimeError("BOT_TOKEN is missing in .env")
    if not teacher_secret:
        raise RuntimeError("TEACHER_SECRET is missing in .env")

    return Config(
        bot_token=bot_token,
        teacher_secret=teacher_secret,
        flask_secret_key=flask_secret_key,
        admin_tg_ids=admin_tg_ids,
    )
