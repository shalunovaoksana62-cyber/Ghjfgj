import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    LabeledPrice,
    PreCheckoutQuery
)

# --- БАЗОВЫЕ НАСТРОЙКИ ---
BOT_TOKEN = "9123572239:AAGpv7hHLDzDW3lpquxNmixNjt_y74uv63A"
ADMIN_ID = 8574772844  # Замените на ваш Telegram ID (узнать можно в @userinfobot)
CONFIG_FILE = "bot_config.json"

# Настройки по умолчанию (создадутся в bot_config.json при первом запуске)
DEFAULT_CONFIG = {
    "tariffs": {
        "1m": {"name": "1 месяц", "days": 30, "price_stars": 100, "price_rub": 199},
        "3m": {"name": "3 месяца", "days": 90, "price_stars": 250, "price_rub": 499},
        "12m": {"name": "1 год", "days": 365, "price_stars": 750, "price_rub": 1490}
    },
    "locations": {
        "nl": {
            "name": "🇳🇱 Нидерланды",
            "ip": "198.51.100.1",
            "port": 443,
            "pbk": "ВАШ_PBK_ОТ_REALITY",
            "sid": "ВАШ_SID",
            "sni": "google.com"
        }
    }
}

# Временная база пользователей (в продакшене замените на SQLite)
users_db = {}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


# --- РАБОТА С КОНФИГОМ (СОХРАНЕНИЕ ТАРИФОВ И ЛОКАЦИЙ) ---
def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(data: dict):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


config = load_config()


# --- СОСТОЯНИЯ FSM ДЛЯ АДМИН-ПАНЕЛИ ---
class AdminStates(StatesGroup):
    # Добавление тарифа
    add_tariff_name = State()
    add_tariff_days = State()
    add_tariff_stars = State()
    add_tariff_rub = State()

    # Редактирование тарифа
    edit_tariff_days = State()
    edit_tariff_price = State()

    # Добавление локации
    add_loc_name = State()
    add_loc_ip = State()
    add_loc_port = State()
    add_loc_pbk = State()
    add_loc_sid = State()


# --- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ---
def is_sub_active(user_id: int) -> bool:
    user = users_db.get(user_id)
    return bool(user and user.get("expires_at") and user["expires_at"] > datetime.now())


def generate_vless_key(user_id: int, loc_code: str) -> str:
    loc = config["locations"].get(loc_code) or next(iter(config["locations"].values()))
    user_uuid = users_db[user_id]["uuid"]
    return (
        f"vless://{user_uuid}@{loc['ip']}:{loc['port']}"
        f"?type=tcp&security=reality&pbk={loc['pbk']}&fp=chrome"
        f"&sni={loc.get('sni', 'google.com')}&sid={loc['sid']}&spx=%2F#VPN_{loc_code.upper()}_{user_id}"
    )


def activate_subscription(user_id: int, days: int):
    now = datetime.now()
    default_loc = next(iter(config["locations"].keys()))
    if user_id not in users_db:
        users_db[user_id] = {
            "uuid": str(uuid.uuid4()),
            "location": default_loc,
            "expires_at": now + timedelta(days=days)
        }
    else:
        current_exp = users_db[user_id]["expires_at"]
        base_date = current_exp if current_exp > now else now
        users_db[user_id]["expires_at"] = base_date + timedelta(days=days)


# --- ПОЛЬЗОВАТЕЛЬСКИЕ КЛАВИАТУРЫ ---
def main_menu_kb(user_id: int) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text="💳 Купить / Продлить подписку", callback_data="tariffs")],
        [InlineKeyboardButton(text="🔑 Мой ключ доступа", callback_data="get_key")],
        [InlineKeyboardButton(text="🌍 Сменить локацию", callback_data="choose_loc")],
        [InlineKeyboardButton(text="📊 Профиль и статус", callback_data="status")],
        [InlineKeyboardButton(text="📱 Инструкция", callback_data="instructions")]
    ]
    if user_id == ADMIN_ID:
        buttons.append([InlineKeyboardButton(text="⚙️ Админ-панель", callback_data="admin_menu")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def tariffs_kb() -> InlineKeyboardMarkup:
    buttons = []
    for code, info in config["tariffs"].items():
        btn_text = f"{info['name']} ({info['days']} дн.) — {info['price_stars']} ⭐️ / {info['price_rub']} ₽"
        buttons.append([InlineKeyboardButton(text=btn_text, callback_data=f"buy_{code}")])
    buttons.append([InlineKeyboardButton(text="⬅️ В главное меню", callback_data="back_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def back_kb(target: str = "back_main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data=target)]
    ])


# ==========================================
#               АДМИН-ПАНЕЛЬ
# ==========================================
def admin_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📦 Управление тарифами", callback_data="adm_tariffs")],
        [InlineKeyboardButton(text="🌍 Управление локациями", callback_data="adm_locations")],
        [InlineKeyboardButton(text="⬅️ В пользовательское меню", callback_data="back_main")]
    ])


@dp.message(Command("admin"))
@dp.callback_query(F.data == "admin_menu")
async def open_admin_panel(event: types.Message | types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = event.from_user.id
    if user_id != ADMIN_ID:
        return

    text = (
        "⚙️ <b>Панель администратора</b>\n\n"
        f"• Активных тарифов: <b>{len(config['tariffs'])}</b>\n"
        f"• Доступных локаций: <b>{len(config['locations'])}</b>\n"
        f"• Пользователей в базе: <b>{len(users_db)}</b>"
    )
    if isinstance(event, types.Message):
        await event.answer(text, parse_mode="HTML", reply_markup=admin_main_kb())
    else:
        await event.message.edit_text(text, parse_mode="HTML", reply_markup=admin_main_kb())
        await event.answer()


# --- АДМИН: УПРАВЛЕНИЕ ТАРИФАМИ ---
@dp.callback_query(F.data == "adm_tariffs")
async def adm_tariffs_list(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    if callback.from_user.id != ADMIN_ID:
        return

    buttons = []
    for code, t in config["tariffs"].items():
        buttons.append([InlineKeyboardButton(
            text=f"✏️ {t['name']} | {t['days']} дн. | {t['price_stars']}⭐️ / {t['price_rub']}₽",
            callback_data=f"adm_t_edit_{code}"
        )])
    buttons.append([InlineKeyboardButton(text="➕ Добавить тариф", callback_data="adm_t_add")])
    buttons.append([InlineKeyboardButton(text="⬅️ В админ-меню", callback_data="admin_menu")])

    await callback.message.edit_text(
        "📦 <b>Управление тарифами:</b>\nНажмите на тариф, чтобы изменить срок, цену или удалить его.",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("adm_t_edit_"))
async def adm_tariff_detail(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    code = callback.data.replace("adm_t_edit_", "")
    t = config["tariffs"].get(code)
    if not t:
        await callback.answer("Тариф не найден", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏳ Изменить срок (дни)", callback_data=f"adm_t_days_{code}")],
        [InlineKeyboardButton(text="💰 Изменить цены", callback_data=f"adm_t_price_{code}")],
        [InlineKeyboardButton(text="🗑 Удалить тариф", callback_data=f"adm_t_del_{code}")],
        [InlineKeyboardButton(text="⬅️ К списку тарифов", callback_data="adm_tariffs")]
    ])
    await callback.message.edit_text(
        f"⚙️ <b>Редактирование тарифа:</b>\n\n"
        f"• Название: <b>{t['name']}</b>\n"
        f"• Срок: <b>{t['days']} дн.</b>\n"
        f"• Цена: <b>{t['price_stars']} ⭐️</b> / <b>{t['price_rub']} ₽</b>",
        parse_mode="HTML",
        reply_markup=kb
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("adm_t_del_"))
async def adm_tariff_delete(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    code = callback.data.replace("adm_t_del_", "")
    if code in config["tariffs"]:
        del config["tariffs"][code]
        save_config(config)
    await callback.answer("Тариф удален ✅", show_alert=True)
    await adm_tariffs_list(callback, None)


# Изменение срока тарифа
@dp.callback_query(F.data.startswith("adm_t_days_"))
async def adm_t_days_start(callback: types.CallbackQuery, state: FSMContext):
    code = callback.data.replace("adm_t_days_", "")
    await state.update_data(edit_code=code)
    await state.set_state(AdminStates.edit_tariff_days)
    await callback.message.edit_text("Введите новый срок действия тарифа в <b>днях</b> (например: <code>45</code>):", parse_mode="HTML")
    await callback.answer()


@dp.message(AdminStates.edit_tariff_days)
async def adm_t_days_save(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID or not message.text.isdigit():
        await message.answer("Введите целое число дней.")
        return
    data = await state.get_data()
    code = data["edit_code"]
    config["tariffs"][code]["days"] = int(message.text)
    save_config(config)
    await state.clear()
    await message.answer(f"✅ Срок тарифа обновлен: <b>{message.text} дн.</b>", parse_mode="HTML", reply_markup=back_kb("adm_tariffs"))


# Изменение цен тарифа
@dp.callback_query(F.data.startswith("adm_t_price_"))
async def adm_t_price_start(callback: types.CallbackQuery, state: FSMContext):
    code = callback.data.replace("adm_t_price_", "")
