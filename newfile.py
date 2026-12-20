import asyncio
import logging
import uuid
import aiohttp
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile

# --- НАСТРОЙКИ ---
BOT_TOKEN = "9123572239:AAGpv7hHLDzDW3lpquxNmixNjt_y74uv63A"
ADMIN_ID = 8574772844  # Ваш Telegram ID

# Параметры вашего сервера (пример для генерации VLESS-ссылки)
SERVER_IP = "198.51.100.1"
SERVER_PORT = 443
PUBLIC_KEY = "ВАШ_PBK_ОТ_REALITY"
SHORT_ID = "ВАШ_SID"
SNI = "https://google.com"

# Временная база в памяти (в продакшене замените на SQLite или PostgreSQL)
users_keys = {}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# --- КЛАВИАТУРЫ ---
def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Получить / Мой ключ", callback_data="get_key")],
        [InlineKeyboardButton(text="📱 Инструкция по подключению", callback_data="instructions")],
        [InlineKeyboardButton(text="📊 Статус подписки", callback_data="status")]
    ])


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back_main")]
    ])


# --- ГЕНЕРАЦИЯ КЛЮЧА (ИНТЕГРАЦИЯ С ПАНЕЛЬЮ) ---
async def create_vpn_key(user_id: int) -> str:
    """
    Здесь должен быть реальный API-запрос к вашей VPN-панели (например, 3X-UI или Marzban),
    который добавляет пользователя на сервер и возвращает готовую ссылку.
    Ниже — пример формирования VLESS Reality ссылки.
    """
    if user_id in users_keys:
        return users_keys[user_id]

    user_uuid = str(uuid.uuid4())
    # Пример API-запроса к панели (раскомментируйте и настройте под свой сервер):
    # async with aiohttp.ClientSession() as session:
    #     await session.post("http://ваш-сервер:панель/api/add_client", json={"id": user_uuid})

    vless_link = (
        f"vless://{user_uuid}@{SERVER_IP}:{SERVER_PORT}"
        f"?type=tcp&security=reality&pbk={PUBLIC_KEY}&fp=chrome"
        f"&sni={SNI}&sid={SHORT_ID}&spx=%2F#VPN_User_{user_id}"
    )
    users_keys[user_id] = vless_link
    return vless_link


# --- ОБРАБОТЧИКИ ---
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        f"👋 **Добро пожаловать в VPN-сервис!**\n\n"
        "• Высокая скорость и стабильное соединение\n"
        "• Современный протокол VLESS Reality\n"
        "• Мгновенная выдача ключа после оплаты\n\n"
        "Выберите нужное действие в меню ниже:",
        parse_mode="HTML",
        reply_markup=main_menu_kb()
    )


@dp.callback_query(F.data == "get_key")
async def process_get_key(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    key = await create_vpn_key(user_id)

    text = (
        "✅ <b>Ваш персональный ключ доступа:</b>\n\n"
        f"<code>{key}</code>\n\n"
        "<i>Нажмите на ключ выше, чтобы скопировать его в буфер обмена, "
        "затем вставьте в приложение.</i>"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_kb())
    await callback.answer()


@dp.callback_query(F.data == "instructions")
async def process_instructions(callback: types.CallbackQuery):
    text = (
        "📱 <b>Как подключиться за 1 минуту:</b>\n\n"
        "1. Скачайте приложение для вашего устройства:\n"
        "• <b>Android:</b> v2rayNG или Hiddify\n"
        "• <b>iOS (iPhone):</b> Streisand или V2Box\n"
        "• <b>Windows / macOS:</b> Hiddify или Nekoray\n\n"
        "2. Скопируйте ключ в разделе <b>«🔑 Получить / Мой ключ»</b>.\n"
        "3. Откройте приложение и нажмите <b>«+» -> «Импорт из буфера обмена»</b>.\n"
        "4. Нажмите кнопку подключения."
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_kb())
    await callback.answer()


@dp.callback_query(F.data == "status")
async def process_status(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    has_key = "Активен ✅" if user_id in users_keys else "Ключ еще не выпущен ❌"
    text = (
        "📊 <b>Ваш профиль:</b>\n\n"
        f"• ID: <code>{user_id}</code>\n"
        f"• Статус ключа: <b>{has_key}</b>\n"
        "• Локация сервера: 🇳🇱 Нидерланды"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=back_kb())
    await callback.answer()


@dp.callback_query(F.data == "back_main")
async def process_back(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "Главное меню. Выберите нужное действие:",
        reply_markup=main_menu_kb()
    )
    await callback.answer()


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
