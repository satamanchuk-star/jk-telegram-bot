"""Why: provide simple game 21 with coins and stats."""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.storage.models import GameStats

router = Router()


@dataclass(slots=True)
class GameSession:
    """In-memory game state for a user."""

    user_id: int
    player_sum: int
    dealer_sum: int


SESSIONS: dict[int, GameSession] = {}


def _draw_card() -> int:
    """Return a random card value."""
    return random.randint(2, 11)


def _keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Build inline keyboard for game actions."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Взять карту", callback_data=f"g21_hit:{user_id}"),
                InlineKeyboardButton(text="Стоп", callback_data=f"g21_stop:{user_id}"),
            ]
        ]
    )


async def _get_stats(session: AsyncSession, user_id: int) -> GameStats:
    """Fetch or create stats for user."""
    stats = await session.get(GameStats, user_id)
    if stats is None:
        stats = GameStats(user_id=user_id, coins=100, games_played=0, wins=0, losses=0)
        session.add(stats)
        await session.commit()
    return stats


@router.message(Command("21"))
@router.message(Command("game21"))
async def handle_start_game(message: Message, session: AsyncSession) -> None:
    """Start new game in games topic."""
    if message.chat.id != settings.forum_chat_id:
        return
    if message.message_thread_id != settings.topic_games:
        return

    if message.from_user.id in SESSIONS:
        await message.reply("Игра уже идет. Нажми кнопки под сообщением.")
        return

    player_sum = _draw_card() + _draw_card()
    dealer_sum = _draw_card()
    SESSIONS[message.from_user.id] = GameSession(
        user_id=message.from_user.id, player_sum=player_sum, dealer_sum=dealer_sum
    )
    await _get_stats(session, message.from_user.id)
    await message.reply(
        f"Твоя сумма: {player_sum}. Карта крупье: {dealer_sum}.",
        reply_markup=_keyboard(message.from_user.id),
    )


@router.callback_query(F.data.startswith("g21_hit:"))
async def handle_hit(callback: CallbackQuery, session: AsyncSession) -> None:
    """Handle draw card action."""
    user_id = int(callback.data.split(":", maxsplit=1)[1])
    if callback.from_user.id != user_id:
        await callback.answer("Эта игра не для вас.", show_alert=True)
        return
    game = SESSIONS.get(user_id)
    if game is None:
        await callback.answer("Игра уже завершена.")
        return

    game.player_sum += _draw_card()
    if game.player_sum > 21:
        await _finish_game(callback, session, result="loss")
        return
    await callback.message.edit_text(
        f"Твоя сумма: {game.player_sum}. Карта крупье: {game.dealer_sum}.",
        reply_markup=_keyboard(user_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("g21_stop:"))
async def handle_stop(callback: CallbackQuery, session: AsyncSession) -> None:
    """Handle stop action."""
    user_id = int(callback.data.split(":", maxsplit=1)[1])
    if callback.from_user.id != user_id:
        await callback.answer("Эта игра не для вас.", show_alert=True)
        return
    game = SESSIONS.get(user_id)
    if game is None:
        await callback.answer("Игра уже завершена.")
        return

    while game.dealer_sum < 17:
        game.dealer_sum += _draw_card()

    if game.dealer_sum > 21 or game.player_sum > game.dealer_sum:
        await _finish_game(callback, session, result="win")
    elif game.player_sum < game.dealer_sum:
        await _finish_game(callback, session, result="loss")
    else:
        await _finish_game(callback, session, result="draw")


async def _finish_game(callback: CallbackQuery, session: AsyncSession, result: str) -> None:
    """Finalize game and update stats."""
    game = SESSIONS.pop(callback.from_user.id, None)
    if game is None:
        return

    stats = await _get_stats(session, callback.from_user.id)
    stats.games_played += 1
    outcome_text = "Ничья."
    delta = 0

    if result == "win":
        stats.wins += 1
        delta = 2 if game.player_sum == 21 else 1
        stats.coins += delta
        outcome_text = f"Ты выиграл! +{delta} монет."
    elif result == "loss":
        stats.losses += 1
        delta = -1
        stats.coins += delta
        outcome_text = "Ты проиграл. -1 монета."

    stats.updated_at = datetime.utcnow()
    await session.commit()

    await callback.message.edit_text(
        "\n".join(
            [
                f"Твоя сумма: {game.player_sum}.",
                f"Сумма крупье: {game.dealer_sum}.",
                outcome_text,
                f"Баланс: {stats.coins} монет.",
            ]
        )
    )
    await callback.answer()


async def post_weekly_rating(bot: Bot, session: AsyncSession) -> None:
    """Post weekly leaderboard to games topic."""
    top_coins = await session.execute(
        select(GameStats).order_by(GameStats.coins.desc()).limit(10)
    )
    top_games = await session.execute(
        select(GameStats).order_by(GameStats.games_played.desc()).limit(10)
    )

    coins_lines = ["Топ по монетам:"]
    for stats in top_coins.scalars():
        coins_lines.append(f"• {stats.user_id}: {stats.coins}")

    games_lines = ["Топ по играм:"]
    for stats in top_games.scalars():
        games_lines.append(f"• {stats.user_id}: {stats.games_played}")

    text = "\n".join(["Еженедельный рейтинг:", *coins_lines, *games_lines])
    await bot.send_message(
        settings.forum_chat_id,
        text,
        message_thread_id=settings.topic_games,
    )
