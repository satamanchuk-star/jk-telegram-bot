"""Why: provide administrative moderation commands."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from aiogram import Bot, Router
from aiogram.filters import Command
from aiogram.types import ChatPermissions, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services.strikes import add_strike
from app.services.telegram import is_admin
from app.storage.models import AdminCoinGrant, GameStats, User

router = Router()


@dataclass(slots=True)
class TargetUser:
    """Resolved target user for admin commands."""

    user_id: int
    username: str | None


ADMIN_HELP = (
    "Админ-команды:\n"
    "/mute <N>m|h|d — мут (ответом или /mute 15m @user)\n"
    "/unmute — снять мут (ответом или /unmute @user)\n"
    "/ban <N>d — бан (ответом или /ban 7d @user)\n"
    "/unban — снять бан (ответом или /unban @user)\n"
    "/strike — страйк (ответом или /strike @user)\n"
    "/addcoins <N> — монеты (ответом или /addcoins 5 @user)"
)


def _parse_duration(raw: str) -> timedelta | None:
    """Parse duration like 15m, 2h, 1d."""
    if len(raw) < 2:
        return None
    value_part = raw[:-1]
    unit = raw[-1]
    if not value_part.isdigit():
        return None
    value = int(value_part)
    if unit == "m":
        return timedelta(minutes=value)
    if unit == "h":
        return timedelta(hours=value)
    if unit == "d":
        return timedelta(days=value)
    return None


async def _resolve_target_str(raw: str, session: AsyncSession) -> TargetUser | None:
    """Resolve target user from raw string."""
    if raw.startswith("@"): 
        username = raw[1:]
        result = await session.execute(select(User).where(User.username == username))
        user = result.scalar_one_or_none()
        if user is None:
            return None
        return TargetUser(user_id=user.user_id, username=user.username)
    if raw.isdigit() or (raw.startswith("-") and raw[1:].isdigit()):
        return TargetUser(user_id=int(raw), username=None)
    return None


async def _resolve_target(message: Message, session: AsyncSession, raw: str | None) -> TargetUser | None:
    """Resolve target user from reply or raw string."""
    if message.reply_to_message and message.reply_to_message.from_user:
        user = message.reply_to_message.from_user
        return TargetUser(user_id=user.id, username=user.username)
    if not raw:
        return None
    return await _resolve_target_str(raw, session)


async def _ensure_admin(message: Message, bot: Bot) -> bool:
    """Check admin privileges and inform if denied."""
    if message.chat.id != settings.forum_chat_id:
        await message.reply("Команды доступны только в основном форуме.")
        return False
    if await is_admin(bot, message.chat.id, message.from_user.id):
        return True
    await message.reply("Команда доступна только администраторам.")
    return False


@router.message(Command("admin"))
async def handle_admin_help(message: Message, bot: Bot) -> None:
    """Show admin commands."""
    if not await _ensure_admin(message, bot):
        return
    await message.reply(ADMIN_HELP)


@router.message(Command("mute"))
async def handle_mute(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Mute target user."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    if len(parts) < 2:
        await message.reply("Укажи длительность, например /mute 15m")
        return
    duration = _parse_duration(parts[1])
    if duration is None:
        await message.reply("Неверный формат времени.")
        return
    target_raw = parts[2] if len(parts) > 2 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return
    await bot.restrict_chat_member(
        settings.forum_chat_id,
        target.user_id,
        until_date=datetime.utcnow() + duration,
        permissions=ChatPermissions(can_send_messages=False),
    )
    await message.reply("Мут применен.")


@router.message(Command("unmute"))
async def handle_unmute(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Remove mute from target user."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    target_raw = parts[1] if len(parts) > 1 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return
    await bot.restrict_chat_member(
        settings.forum_chat_id,
        target.user_id,
        permissions=ChatPermissions(can_send_messages=True),
    )
    await message.reply("Мут снят.")


@router.message(Command("ban"))
async def handle_ban(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Ban target user for N days."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    if len(parts) < 2:
        await message.reply("Укажи длительность, например /ban 7d")
        return
    duration = _parse_duration(parts[1])
    if duration is None:
        await message.reply("Неверный формат времени.")
        return
    target_raw = parts[2] if len(parts) > 2 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return
    await bot.ban_chat_member(
        settings.forum_chat_id,
        target.user_id,
        until_date=datetime.utcnow() + duration,
    )
    await message.reply("Бан применен.")


@router.message(Command("unban"))
async def handle_unban(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Unban target user."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    target_raw = parts[1] if len(parts) > 1 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return
    await bot.unban_chat_member(settings.forum_chat_id, target.user_id)
    await message.reply("Бан снят.")


@router.message(Command("strike"))
async def handle_strike(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Issue strike to target user."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    target_raw = parts[1] if len(parts) > 1 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return
    strike_count = await add_strike(session, target.user_id)
    await message.reply(f"Страйк выдан. Теперь страйков: {strike_count}")


@router.message(Command("addcoins"))
async def handle_addcoins(message: Message, session: AsyncSession, bot: Bot) -> None:
    """Grant coins to target user within limits."""
    if not await _ensure_admin(message, bot):
        return
    parts = message.text.split() if message.text else []
    if len(parts) < 2:
        await message.reply("Укажи количество монет: /addcoins 5")
        return
    if not parts[1].isdigit():
        await message.reply("Нужно число.")
        return
    amount = int(parts[1])
    if amount > 10:
        await message.reply("За раз можно добавить не более 10 монет.")
        return
    target_raw = parts[2] if len(parts) > 2 else None
    target = await _resolve_target(message, session, target_raw)
    if target is None:
        await message.reply("Не найден пользователь.")
        return

    today = date.today()
    grant = await session.execute(
        select(AdminCoinGrant).where(
            AdminCoinGrant.user_id == target.user_id, AdminCoinGrant.date == today
        )
    )
    grant_row = grant.scalar_one_or_none()
    if grant_row is None:
        grant_row = AdminCoinGrant(user_id=target.user_id, date=today, granted_sum=0)
        session.add(grant_row)
    if grant_row.granted_sum + amount > 10:
        await message.reply("Дневной лимит 10 монет уже исчерпан.")
        return

    stats = await session.get(GameStats, target.user_id)
    if stats is None:
        stats = GameStats(user_id=target.user_id, coins=100, games_played=0, wins=0, losses=0)
        session.add(stats)
    stats.coins += amount
    grant_row.granted_sum += amount
    await session.commit()

    await message.reply(f"Начислено {amount} монет.")
