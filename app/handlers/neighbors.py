"""Why: help neighbors introduce themselves once."""
from __future__ import annotations

from dataclasses import dataclass

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.base import StorageKey
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.storage.models import NeighborsProfile

router = Router()


class NeighborForm(StatesGroup):
    """FSM states for neighbor introduction."""

    name = State()
    building = State()
    apt = State()
    about = State()


@dataclass(slots=True)
class NeighborContext:
    """Context of where to continue the dialog."""

    chat_id: int
    thread_id: int | None


def _context_state(state: FSMContext, chat_id: int, user_id: int) -> FSMContext:
    """Create FSM context for specific chat."""
    return FSMContext(
        storage=state.storage,
        key=StorageKey(chat_id=chat_id, user_id=user_id, bot_id=state.key.bot_id),
    )


async def _start_dialog(bot: Bot, user_id: int, context: NeighborContext, state: FSMContext) -> None:
    """Start form dialog in DM or fallback to topic."""
    try:
        await bot.send_message(user_id, "Как тебя зовут?")
        context_state = _context_state(state, user_id, user_id)
        await context_state.update_data(reply_chat_id=user_id, reply_thread_id=None)
        await context_state.set_state(NeighborForm.name)
    except TelegramForbiddenError:
        await bot.send_message(
            context.chat_id,
            "Как тебя зовут?",
            message_thread_id=context.thread_id,
        )
        context_state = _context_state(state, context.chat_id, user_id)
        await context_state.update_data(
            reply_chat_id=context.chat_id, reply_thread_id=context.thread_id
        )
        await context_state.set_state(NeighborForm.name)


@router.message()
async def handle_neighbors_trigger(message: Message, session: AsyncSession) -> None:
    """Offer introduction form on first message in neighbors topic."""
    if message.chat.id != settings.forum_chat_id:
        return
    if message.message_thread_id != settings.topic_neighbors:
        return
    profile = await session.get(NeighborsProfile, message.from_user.id)
    if profile is not None:
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Представиться",
                    callback_data=f"neighbor_form:{message.from_user.id}",
                )
            ]
        ]
    )
    await message.reply(
        "Привет! Давай познакомимся? Короткая анкета займет минуту.",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("neighbor_form:"))
async def handle_neighbors_start(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    """Start neighbor form from callback."""
    user_id = int(callback.data.split(":", maxsplit=1)[1])
    if callback.from_user.id != user_id:
        await callback.answer("Эта анкета не для вас.", show_alert=True)
        return

    await callback.answer()
    context = NeighborContext(chat_id=callback.message.chat.id, thread_id=callback.message.message_thread_id)
    await _start_dialog(bot, callback.from_user.id, context, state)


@router.message(NeighborForm.name)
async def handle_neighbor_name(message: Message, state: FSMContext, bot: Bot) -> None:
    """Collect name for neighbor profile."""
    await state.update_data(name=message.text)
    data = await state.get_data()
    await bot.send_message(
        data["reply_chat_id"],
        "Дом/корпус/квартира (минимум дом или корпус).",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.set_state(NeighborForm.building)


@router.message(NeighborForm.building)
async def handle_neighbor_building(message: Message, state: FSMContext, bot: Bot) -> None:
    """Collect building for neighbor profile."""
    await state.update_data(building=message.text)
    data = await state.get_data()
    await bot.send_message(
        data["reply_chat_id"],
        "Квартира (если хочешь).",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.set_state(NeighborForm.apt)


@router.message(NeighborForm.apt)
async def handle_neighbor_apt(message: Message, state: FSMContext, bot: Bot) -> None:
    """Collect optional apartment."""
    await state.update_data(apt=message.text)
    data = await state.get_data()
    await bot.send_message(
        data["reply_chat_id"],
        "Пару слов о себе (опционально).",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.set_state(NeighborForm.about)


@router.message(NeighborForm.about)
async def handle_neighbor_about(
    message: Message, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    """Finalize neighbor profile and post greeting."""
    await state.update_data(about=message.text)
    data = await state.get_data()
    profile = NeighborsProfile(
        user_id=message.from_user.id,
        name=data.get("name", ""),
        building=data.get("building", ""),
        apt=data.get("apt"),
        about=data.get("about"),
    )
    session.add(profile)
    await session.commit()

    greeting_lines = [
        f"Приветствуем @{message.from_user.username or message.from_user.full_name}!",
        f"Имя: {data.get('name')}",
        f"Дом/корпус: {data.get('building')}",
    ]
    if data.get("apt"):
        greeting_lines.append(f"Квартира: {data.get('apt')}")
    if data.get("about"):
        greeting_lines.append(f"О себе: {data.get('about')}")

    await bot.send_message(
        settings.forum_chat_id,
        "\n".join(greeting_lines),
        message_thread_id=settings.topic_neighbors,
    )
    await bot.send_message(
        data["reply_chat_id"],
        "Спасибо! Приветствие опубликовано.",
        message_thread_id=data.get("reply_thread_id"),
    )
    await state.clear()
