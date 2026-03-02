import logging
from aiogram import Router, Bot
from aiogram.types import Message
from aiogram.filters import Command
from database import Database

logger = logging.getLogger(__name__)
router = Router()


async def _is_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Check if user is an admin or creator of the chat."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ("administrator", "creator")
    except Exception:
        return False


@router.message(Command("rag_bot"))
async def cmd_rag_bot(message: Message, bot: Bot, db: Database):
    """Admin command: reply to a message with /rag_bot to save it to the RAG database."""
    if not message.from_user:
        return

    # Only works in groups
    if message.chat.type == "private":
        await message.reply("Эта команда работает только в групповых чатах.")
        return

    # Check admin rights
    if not await _is_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("Эта команда доступна только администраторам.")
        return

    # Must be a reply to a message
    if not message.reply_to_message:
        await message.reply(
            "Используйте эту команду как реплай на сообщение, "
            "которое хотите добавить в базу знаний бота."
        )
        return

    target = message.reply_to_message

    # Must have text
    if not target.text:
        await message.reply("Сообщение должно содержать текст.")
        return

    # Save to database
    source_user = target.from_user
    added = await db.add_rag_message(
        chat_id=message.chat.id,
        message_id=target.message_id,
        user_id=source_user.id if source_user else None,
        username=source_user.username or source_user.full_name if source_user else None,
        text=target.text,
        added_by_id=message.from_user.id,
        added_by_username=message.from_user.username or message.from_user.full_name,
    )

    if added:
        count = await db.count_rag_messages(message.chat.id)
        await message.reply(
            f"Сообщение добавлено в базу знаний бота.\n"
            f"Всего сообщений в базе для этого чата: {count}"
        )
    else:
        await message.reply("Это сообщение уже есть в базе знаний.")


@router.message(Command("rag_delete"))
async def cmd_rag_delete(message: Message, bot: Bot, db: Database):
    """Admin command: reply to a message with /rag_delete to remove it from the RAG database."""
    if not message.from_user:
        return

    if message.chat.type == "private":
        await message.reply("Эта команда работает только в групповых чатах.")
        return

    if not await _is_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("Эта команда доступна только администраторам.")
        return

    if not message.reply_to_message:
        await message.reply("Используйте эту команду как реплай на сообщение для удаления из базы.")
        return

    removed = await db.delete_rag_message(
        message.chat.id, message.reply_to_message.message_id
    )
    if removed:
        await message.reply("Сообщение удалено из базы знаний.")
    else:
        await message.reply("Это сообщение не найдено в базе знаний.")


@router.message(Command("rag_count"))
async def cmd_rag_count(message: Message, db: Database):
    """Show how many messages are in the RAG database for this chat."""
    count = await db.count_rag_messages(message.chat.id)
    await message.reply(f"В базе знаний для этого чата: {count} сообщений.")


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.reply(
        "<b>Команды бота:</b>\n\n"
        "<b>Для администраторов:</b>\n"
        "/rag_bot — реплай на сообщение, чтобы добавить его в базу знаний бота\n"
        "/rag_delete — реплай на сообщение, чтобы удалить его из базы знаний\n"
        "/rag_count — количество сообщений в базе знаний\n\n"
        "<b>Для всех:</b>\n"
        "/help — показать эту справку\n\n"
        "Бот отвечает на сообщения в чате, используя контекст из базы знаний. "
        "Упомяните бота или ответьте на его сообщение, чтобы задать вопрос.",
        parse_mode="HTML",
    )
