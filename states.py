from aiogram.fsm.state import State, StatesGroup


class RegisterStudent(StatesGroup):
    full_name = State()
    class_name = State()
    contact = State()


class RegisterTeacher(StatesGroup):
    full_name = State()
    contact = State()
    secret = State()


class ChatState(StatesGroup):
    active = State()
