"""Why: collect gate problem reports via a short form."""
from __future__ import annotations

from dataclasses import dataclass

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from app.config import settings

router = Router()


TRIGGERS = [
    "не смог проехать",
    "закрыт шлагбаум",
    "не работает шлагбаум",
    "проблема со шлагбаумом",
]


class GateForm(StatesGroup):
    """FSM states for gate form."""

    date_time = State()
    car_number = State()
    in_database = State()


@dataclass(slots=True)
class GateContext:
    """Context of where to continue the dialog."""

    chat_id: int
    thread_id: int | None


def _context_state(state: FSMContext, chat_id: int, user_id: int) -> FSMContext:
    """Create FSM context for specific chat."""
    return FSMContext(
        storage=state.storage,
        key=StorageKey(chat_id=chat_id, user_id=user_id, bot_id=state.key.bot_id),
    )


async def _start_dialog(bot: Bot, user_id: int, context: GateContext, state: FSMContext) -> None:
    """Start form dialog in DM or fallback to topic."""
    try:
        await bot.send_message(user_id, "Опиши дату и время попытки проезда.")
        context_state = _context_state(state, user_id, user_id)
        await context_state.update_data(reply_chat_id=user_id, reply_thread_id=None)
        await context_state.set_state(GateForm.date_time)
    except TelegramForbiddenError:
        await bot.send_message(
            context.chat_id,
            "Опиши дату и время попытки проезда.",
            message_thread_id=context.thread_id,
        )
        context_state = _context_state(state, context.chat_id, user_id)
        await context_state.update_data(
            reply_chat_id=context.chat_id, reply_thread_id=context.thread_id
        )
        await context_state.set_state(GateForm.date_time)


@router.message()
async def handle_gate_trigger(message: Message) -> None:
    """Detect gate issues and offer a form."""
    if message.chat.id != settings.forum_chat_id:
        return
    if message.message_thread_id != settings.topic_gate:
        return
    if not message.text:
        return
    text_lower = message.text.lower()
    if not any(trigger in text_lower for trigger in TRIGGERS):
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Заполнить анкету",
                    callback_data=f"gate_form:{message.from_user.id}",
                )
            ]
        ]
    )
    await message.reply(
        "Похоже, есть проблема со шлагбаумом. Заполним анкету?",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("gate_form:"))
async def handle_gate_start(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    """Start gate form from callback."""
    user_id = int(callback.data.split(":", maxsplit=1)[1])
    if callback.from_user.id != user_id:
        await callback.answer("Эта анкета не для вас.", show_alert=True)
        return

    await callback.answer()
    context = GateContext(chat_id=callback.message.chat.id, thread_id=callback.message.message_thread_id)
    await _start_dialog(bot, callback.from_user.id, context, state)


@router.message(GateForm.date_time)
async def handle_gate_date(message: Message, state: FSMContext, bot: Bot) -> None:
    """Collect date and time for gate report."""
    await state.update_data(date_time=message.text)
    data = await state.get_data()
    await bot.send_message(
        data["reply_chat_id"],
        "Номер автомобиля?",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.set_state(GateForm.car_number)


@router.message(GateForm.car_number)
async def handle_gate_car(message: Message, state: FSMContext, bot: Bot) -> None:
    """Collect car number for gate report."""
    await state.update_data(car_number=message.text)
    data = await state.get_data()
    await bot.send_message(
        data["reply_chat_id"],
        "Вносили номер в постоянную базу? (да/нет)",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.set_state(GateForm.in_database)


@router.message(GateForm.in_database)
async def handle_gate_done(message: Message, state: FSMContext, bot: Bot) -> None:
    """Finalize gate form and send to admin log."""
    await state.update_data(in_database=message.text)
    data = await state.get_data()
    report = (
        "#проблема_шлагбаум\n"
        f"Пользователь: @{message.from_user.username or message.from_user.full_name} "
        f"({message.from_user.id})\n"
        f"Дата/время: {data.get('date_time')}\n"
        f"Авто: {data.get('car_number')}\n"
        f"В базе: {data.get('in_database')}"
    )
    await bot.send_message(settings.admin_log_chat_id, report)
    await bot.send_message(
        data["reply_chat_id"],
        "Заявка отправлена, спасибо!",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.clear()
