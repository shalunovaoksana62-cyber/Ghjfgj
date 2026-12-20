import asyncio
import json
import os
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)

# ================= НАСТРОЙКИ =================
BOT_TOKEN = "9123572239:AAGpv7hHLDzDW3lpquxNmixNjt_y74uv63A"
ADMIN_IDS = [8574772844]  # Замените на ваш числовой Telegram ID
CONFIG_FILE = "bot_config.json"
USERS_FILE = "users_db.json"

# Базовая конфигурация (создастся автоматически при первом запуске)
DEFAULT_CONFIG = {
    "tariffs": {
        "t1": {"name": "1 месяц", "days": 30, "stars": 100},
        "t3": {"name": "3 месяца", "days": 90, "stars": 250},
        "t12": {"name": "1 год", "days": 365, "stars": 800},
    },
    "locations": {
        "nl": {
            "name": "🇳🇱 Нидерланды (Амстердам)",
            "key": "vless://11111111-1111-1111-1111-111111111111@https://example.com",
        },
        "de": {
            "name": "🇩🇪 Германия (Франкфурт)",
            "key": "vless://22222222-2222-2222-2222-222222222222@https://example.com",
        },
    },
}


# ================= РАБОТА С БАЗОЙ И КОНФИГОМ =================
def load_json(filename: str, default_data: dict) -> dict:
    if not os.path.exists(filename):
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(default_data, f, ensure_ascii=False, indent=4)
        return default_data
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(filename: str, data: dict):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


config = load_json(CONFIG_FILE, DEFAULT_CONFIG)
users_db = load_json(USERS_FILE, {})


def get_user(user_id: int) -> dict:
    uid = str(user_id)
    if uid not in users_db:
        users_db[uid] = {"expires_at": None, "location": None}
        save_json(USERS_FILE, users_db)
    return users_db[uid]


def is_sub_active(user_data: dict) -> bool:
    if not user_data.get("expires_at"):
        return False
    exp = datetime.fromisoformat(user_data["expires_at"])
    return exp > datetime.now()


# ================= СОСТОЯНИЯ (FSM) ДЛЯ АДМИНКИ =================
class AdminStates(StatesGroup):
    waiting_tariff_data = State()
    waiting_edit_tariff = State()
    waiting_location_data = State()


# ================= КЛАВИАТУРЫ =================
def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Купить / Продлить подписку", callback_data="menu_tariffs")],
            [InlineKeyboardButton(text="🌍 Выбрать локацию и получить ключ", callback_data="menu_locations")],
            [InlineKeyboardButton(text="👤 Мой профиль", callback_data="menu_profile")],
            [InlineKeyboardButton(text="📖 Инструкция по подключению", callback_data="menu_help")],
        ]
    )


def back_to_main_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🔙 В главное меню", callback_data="back_main")]]
    )


# ================= РОУТЕР И ОБРАБОТЧИКИ =================
router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message):
    get_user(message.from_user.id)
    text = (
        "👋 **Добро пожаловать в VPN-сервис!**\n\n"
        "• Высокая скорость и стабильное соединение\n"
        "• Современный протокол VLESS Reality\n"
        "• Мгновенная выдача ключа после оплаты\n\n"
        "Выберите нужное действие в меню ниже:"
    )
    await message.answer(text, reply_markup=main_menu_kb(), parse_mode="Markdown")


@router.callback_query(F.data == "back_main")
async def cb_back_main(callback: CallbackQuery):
    await callback.message.edit_text(
        "Главное меню. Выберите действие:", reply_markup=main_menu_kb()
    )
    await callback.answer()


# --- ПРОФИЛЬ ---
@router.callback_query(F.data == "menu_profile")
async def cb_profile(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    if is_sub_active(user):
        exp_date = datetime.fromisoformat(user["expires_at"]).strftime("%d.%m.%Y %H:%M")
        status = f"✅ Активна до **{exp_date}**"
    else:
        status = "❌ Не активна"

    loc_id = user.get("location")
    loc_name = config["locations"].get(loc_id, {}).get("name", "Не выбрана")

    text = (
        f"👤 **Ваш профиль**\n\n"
        f"🆔 ID: `{callback.from_user.id}`\n"
        f"📅 Подписка: {status}\n"
        f"🌍 Текущая локация: **{loc_name}**"
    )
    await callback.message.edit_text(text, reply_markup=back_to_main_kb(), parse_mode="Markdown")
    await callback.answer()


# --- ТАРИФЫ И ОПЛАТА ---
@router.callback_query(F.data == "menu_tariffs")
async def cb_tariffs(callback: CallbackQuery):
    buttons = []
    for tid, tdata in config["tariffs"].items():
        btn_text = f"{tdata['name']} — {tdata['stars']} ⭐️"
        buttons.append([InlineKeyboardButton(text=btn_text, callback_data=f"buy_{tid}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_main")])

    await callback.message.edit_text(
        "💳 **Выберите тарифный план:**\nОплата производится в Telegram Stars.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("buy_"))
async def cb_buy_tariff(callback: CallbackQuery):
    tid = callback.data.split("_", 1)[1]
    tariff = config["tariffs"].get(tid)
    if not tariff:
        await callback.answer("Тариф не найден.", show_alert=True)
        return

    await callback.message.answer_invoice(
        title=f"VPN Подписка: {tariff['name']}",
        description=f"Доступ ко всем локациям VPN на {tariff['days']} дн.",
        payload=f"tariff_{tid}",
        currency="XTR",  # Валюта Telegram Stars
        prices=[LabeledPrice(label=tariff["name"], amount=tariff["stars"])],
    )
    await callback.answer()


@router.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    tid = payload.split("_", 1)[1]
    tariff = config["tariffs"].get(tid)
    days = tariff["days"] if tariff else 30

    user = get_user(message.from_user.id)
    now = datetime.now()
    if is_sub_active(user):
        current_exp = datetime.fromisoformat(user["expires_at"])
        new_exp = current_exp + timedelta(days=days)
    else:
        new_exp = now + timedelta(days=days)

    user["expires_at"] = new_exp.isoformat()
    save_json(USERS_FILE, users_db)

    await message.answer(
        f"🎉 **Оплата прошла успешно!**\n\n"
        f"Подписка продлена на **{days} дн.** (до {new_exp.strftime('%d.%m.%Y %H:%M')}).\n"
        f"Теперь выберите локацию в меню, чтобы получить ключ.",
        reply_markup=main_menu_kb(),
        parse_mode="Markdown",
    )


# --- ЛОКАЦИИ И ВЫДАЧА КЛЮЧА ---
@router.callback_query(F.data == "menu_locations")
async def cb_locations(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    if not is_sub_active(user):
        await callback.answer("❌ У вас нет активной подписки! Сначала выберите тариф.", show_alert=True)
        return

    buttons = []
    for lid, ldata in config["locations"].items():
        buttons.append([InlineKeyboardButton(text=ldata["name"], callback_data=f"loc_{lid}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="back_main")])

    await callback.message.edit_text(
        "🌍 **Выберите локацию сервера:**",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("loc_"))
async def cb_select_location(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    if not is_sub_active(user):
        await callback.answer("❌ Срок подписки истек.", show_alert=True)
        return

    lid = callback.data.split("_", 1)[1]
    loc = config["locations"].get(lid)
    if not loc:
        await callback.answer("Локация не найдена.", show_alert=True)
        return

    user["location"] = lid
    save_json(USERS_FILE, users_db)

    text = (
        f"✅ Выбрана локация: **{loc['name']}**\n\n"
        f"🔑 **Ваш ключ доступа** (нажмите, чтобы скопировать):\n"
        f"`{loc['key']}`\n\n"
        f"Вставьте этот ключ в приложение (v2rayNG, Streisand или Hiddify)."
    )
    await callback.message.edit_text(text, reply_markup=back_to_main_kb(), parse_mode="Markdown")
    await callback.answer()


# --- ИНСТРУКЦИЯ ---
@router.callback_query(F.data == "menu_help")
async def cb_help(callback: CallbackQuery):
    text = (
        "📖 **Как подключиться:**\n\n"
        "1. Скачайте приложение для вашей платформы:\n"
        "   • **Android:** v2rayNG или Hiddify\n"
        "   • **iOS / macOS:** Streisand или FoXray\n"
        "   • **Windows:** Hiddify или Nekoray\n"
        "2. Скопируйте ключ в разделе «Выбрать локацию».\n"
        "3. В приложении нажмите **«+» -> «Импорт из буфера обмена»**.\n"
        "4. Нажмите кнопку подключения."
    )
    await callback.message.edit_text(text, reply_markup=back_to_main_kb(), parse_mode="Markdown")
    await callback.answer()


# ================= АДМИН-ПАНЕЛЬ (/admin) =================
def admin_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить тариф", callback_data="adm_add_tariff")],
