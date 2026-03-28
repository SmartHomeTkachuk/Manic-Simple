import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import random

from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, ReplyKeyboardRemove, InputFile, FSInputFile
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.utils.keyboard import InlineKeyboardBuilder

# --- КОНФИГУРАЦИЯ ---
BOT_TOKEN = "8719927422:AAHL1qs4yaoDhoD07Brj65oD5ZhpnoTHM-M"
ADMIN_ID = 8362954736  # Ваш ID (можно оставить для получения уведомлений)
OWNER_CONTACT = "t.me/PythonBotDeveloper"

# --- ДАННЫЕ САЛОНА ---
MASTERS = {
    "anna": {"name": "Анна", "rating": 4.9, "photo": None},
    "elena": {"name": "Елена", "rating": 4.8, "photo": None},
    "maria": {"name": "Мария", "rating": 5.0, "photo": None}
}

SERVICES = {
    "manicure": {"name": "Маникюр", "price": 800, "duration": 60},
    "pedicure": {"name": "Педикюр", "price": 1200, "duration": 90},
    "coating": {"name": "Покрытие гель-лак", "price": 500, "duration": 40},
    "design": {"name": "Дизайн (1 ноготь)", "price": 100, "duration": 15}
}

# Доступные слоты (для демо)
TIME_SLOTS = ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"]

# Портфолио по категориям (ссылки на фото)
PORTFOLIO = {
    "french": {
        "name": "Френч",
        "photos": [
            "https://example.com/french1.jpg",
            "https://example.com/french2.jpg"
        ]
    },
    "gradient": {
        "name": "Градиент",
        "photos": [
            "https://example.com/gradient1.jpg",
            "https://example.com/gradient2.jpg"
        ]
    },
    "stamping": {
        "name": "Стемпинг",
        "photos": [
            "https://example.com/stamping1.jpg",
            "https://example.com/stamping2.jpg"
        ]
    },
    "nude": {
        "name": "Натуральный",
        "photos": [
            "https://example.com/nude1.jpg",
            "https://example.com/nude2.jpg"
        ]
    }
}

# --- FSM состояния ---
class Booking(StatesGroup):
    master = State()
    service = State()
    date = State()
    time = State()
    confirm = State()

class Question(StatesGroup):
    text = State()

class DesignPhoto(StatesGroup):
    waiting_photo = State()

# --- Данные пользователей ---
users: Dict[int, Dict] = {}
appointments: List[Dict] = []

def get_user(user_id: int) -> Dict:
    if user_id not in users:
        users[user_id] = {
            "bonuses": 0,
            "appointments": [],
            "name": None
        }
    return users[user_id]

def get_available_dates():
    """Возвращает даты на ближайшие 7 дней в формате ДД.ММ"""
    today = datetime.now()
    dates = []
    for i in range(1, 8):
        date = today + timedelta(days=i)
        dates.append(date.strftime("%d.%m"))
    return dates

def get_available_slots(date_str: str):
    """Для демо возвращает все слоты, кроме уже занятых (в памяти)"""
    # Здесь можно добавить логику проверки занятости
    return TIME_SLOTS.copy()

# --- Клавиатуры ---
def main_menu_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="💅 Записаться", callback_data="booking_start")
    builder.button(text="📋 Мои записи", callback_data="my_appointments")
    builder.button(text="🖼 Портфолио", callback_data="portfolio_menu")
    builder.button(text="🎁 Бонусы", callback_data="bonus_info")
    builder.button(text="❓ Задать вопрос мастеру", callback_data="ask_question")
    builder.button(text="📞 Контакты", callback_data="contacts")
    builder.adjust(2)
    return builder.as_markup()

def back_to_menu_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🏠 Главное меню", callback_data="main_menu")
    return builder.as_markup()

def masters_keyboard():
    builder = InlineKeyboardBuilder()
    for mid, m in MASTERS.items():
        builder.button(text=f"{m['name']} ⭐ {m['rating']}", callback_data=f"master_{mid}")
    builder.button(text="🔙 Назад", callback_data="main_menu")
    builder.adjust(1)
    return builder.as_markup()

def services_keyboard():
    builder = InlineKeyboardBuilder()
    for sid, s in SERVICES.items():
        builder.button(text=f"{s['name']} - {s['price']}₽", callback_data=f"service_{sid}")
    builder.button(text="🔙 Назад", callback_data="booking_start")
    builder.adjust(1)
    return builder.as_markup()

def dates_keyboard():
    builder = InlineKeyboardBuilder()
    for date in get_available_dates():
        builder.button(text=date, callback_data=f"date_{date}")
    builder.button(text="🔙 Назад", callback_data="booking_start")
    builder.adjust(2)
    return builder.as_markup()

def times_keyboard(date: str, master_id: str):
    builder = InlineKeyboardBuilder()
    slots = get_available_slots(date)
    for slot in slots:
        builder.button(text=slot, callback_data=f"time_{slot}")
    builder.button(text="🔙 Назад", callback_data=f"booking_date")
    builder.adjust(3)
    return builder.as_markup()

def portfolio_categories_keyboard():
    builder = InlineKeyboardBuilder()
    for key, cat in PORTFOLIO.items():
        builder.button(text=cat["name"], callback_data=f"portfolio_{key}")
    builder.button(text="🏠 Главное меню", callback_data="main_menu")
    builder.adjust(2)
    return builder.as_markup()

def design_photos_keyboard(category: str):
    builder = InlineKeyboardBuilder()
    photos = PORTFOLIO[category]["photos"]
    for idx, photo in enumerate(photos):
        builder.button(text=f"Фото {idx+1}", url=photo)
    builder.button(text="🔙 Назад", callback_data="portfolio_menu")
    builder.adjust(2)
    return builder.as_markup()

# --- Обработчики ---
router = Router()
bot: Bot = None

@router.message(Command("start"))
async def cmd_start(message: Message):
    welcome_text = (
        "💅 *Добро пожаловать в студию маникюра «NailArt»!*\n"
        "_Бот создан в рамках портфолио._\n\n"
        "✨ *Что умеет:*\n"
        "• Запись к мастерам с выбором услуги, даты и времени\n"
        "• Портфолио работ по категориям\n"
        "• Бонусная система (5% от стоимости заказа)\n"
        "• Личный кабинет с историей записей\n"
        "• Возможность задать вопрос мастеру\n"
        "• Подбор дизайна по фото\n\n"
        "👇 *Выберите действие:*"
    )
    await message.answer(welcome_text, parse_mode="Markdown", reply_markup=main_menu_keyboard())

@router.callback_query(F.data == "main_menu")
async def back_to_main(callback: CallbackQuery):
    await callback.message.edit_text(
        "Главное меню. Выберите действие:",
        reply_markup=main_menu_keyboard()
    )
    await callback.answer()

# ----- ЗАПИСЬ -----
@router.callback_query(F.data == "booking_start")
async def booking_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "💅 *Запись на услугу*\n\nВыберите мастера:",
        parse_mode="Markdown",
        reply_markup=masters_keyboard()
    )
    await state.set_state(Booking.master)
    await callback.answer()

@router.callback_query(Booking.master, F.data.startswith("master_"))
async def booking_master(callback: CallbackQuery, state: FSMContext):
    master_id = callback.data.split("_")[1]
    await state.update_data(master_id=master_id)
    await callback.message.edit_text(
        "Выберите услугу:",
        reply_markup=services_keyboard()
    )
    await state.set_state(Booking.service)
    await callback.answer()

@router.callback_query(Booking.service, F.data.startswith("service_"))
async def booking_service(callback: CallbackQuery, state: FSMContext):
    service_id = callback.data.split("_")[1]
    await state.update_data(service_id=service_id)
    await callback.message.edit_text(
        "Выберите дату:",
        reply_markup=dates_keyboard()
    )
    await state.set_state(Booking.date)
    await callback.answer()

@router.callback_query(Booking.date, F.data.startswith("date_"))
async def booking_date(callback: CallbackQuery, state: FSMContext):
    date_str = callback.data.split("_")[1]
    await state.update_data(date=date_str)
    data = await state.get_data()
    await callback.message.edit_text(
        f"Выберите время (дата: {date_str}):",
        reply_markup=times_keyboard(date_str, data["master_id"])
    )
    await state.set_state(Booking.time)
    await callback.answer()

@router.callback_query(Booking.time, F.data.startswith("time_"))
async def booking_time(callback: CallbackQuery, state: FSMContext):
    time_slot = callback.data.split("_")[1]
    await state.update_data(time=time_slot)
    data = await state.get_data()
    master = MASTERS[data["master_id"]]
    service = SERVICES[data["service_id"]]
    total = service["price"]
    text = (
        f"✅ *Подтверждение записи*\n\n"
        f"Мастер: {master['name']}\n"
        f"Услуга: {service['name']}\n"
        f"Дата: {data['date']}\n"
        f"Время: {time_slot}\n"
        f"Стоимость: {total}₽\n\n"
        f"Подтвердите запись:"
    )
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Да, записаться", callback_data="confirm_yes")
    builder.button(text="❌ Отмена", callback_data="booking_start")
    builder.adjust(1)
    await callback.message.edit_text(text, reply_markup=builder.as_markup())
    await state.set_state(Booking.confirm)
    await callback.answer()

@router.callback_query(Booking.confirm, F.data == "confirm_yes")
async def booking_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    user_id = callback.from_user.id
    user = get_user(user_id)
    master = MASTERS[data["master_id"]]
    service = SERVICES[data["service_id"]]

    appointment_id = len(appointments) + 1
    appointment = {
        "id": appointment_id,
        "user_id": user_id,
        "username": callback.from_user.username or callback.from_user.full_name,
        "master_id": data["master_id"],
        "service_id": data["service_id"],
        "date": data["date"],
        "time": data["time"],
        "status": "active",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    appointments.append(appointment)
    user["appointments"].append(appointment_id)

    # Начисляем бонусы (5% от стоимости)
    bonus_earned = int(service["price"] * 0.05)
    user["bonuses"] += bonus_earned

    # Сообщение пользователю
    text = (
        f"✅ *Вы успешно записаны!*\n\n"
        f"Номер записи: #{appointment_id}\n"
        f"Мастер: {master['name']}\n"
        f"Услуга: {service['name']}\n"
        f"Дата: {data['date']}\n"
        f"Время: {data['time']}\n"
        f"Стоимость: {service['price']}₽\n\n"
        f"🎁 Начислено бонусов: {bonus_earned}₽\n"
        f"Ваш баланс: {user['bonuses']}₽\n\n"
        "Ждём вас в салоне!"
    )
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=back_to_menu_keyboard())

    # Уведомление администратору
    if ADMIN_ID:
        admin_text = (
            f"📅 *Новая запись #{appointment_id}*\n"
            f"👤 {appointment['username']} (ID: {user_id})\n"
            f"💅 Мастер: {master['name']}\n"
            f"🛠 Услуга: {service['name']}\n"
            f"📅 {data['date']} {data['time']}\n"
            f"💰 {service['price']}₽"
        )
        try:
            await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
        except:
            pass

    await state.clear()
    await callback.answer()

# ----- МОИ ЗАПИСИ -----
@router.callback_query(F.data == "my_appointments")
async def show_appointments(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    user_appointments = [a for a in appointments if a["user_id"] == callback.from_user.id]
    if not user_appointments:
        await callback.answer("У вас пока нет записей.", show_alert=True)
        return
    text = "*📋 Ваши записи:*\n\n"
    for app in user_appointments[-5:]:  # последние 5
        master = MASTERS[app["master_id"]]
        service = SERVICES[app["service_id"]]
        text += (
            f"🔹 *#{app['id']}* {app['date']} {app['time']}\n"
            f"Мастер: {master['name']}\n"
            f"Услуга: {service['name']}\n\n"
        )
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=back_to_menu_keyboard())
    await callback.answer()

# ----- БОНУСЫ -----
@router.callback_query(F.data == "bonus_info")
async def bonus_info(callback: CallbackQuery):
    user = get_user(callback.from_user.id)
    text = (
        f"🎁 *Ваш бонусный баланс:* {user['bonuses']}₽\n\n"
        "Бонусы начисляются за каждую запись — 5% от стоимости услуги.\n"
        "Вы можете использовать бонусы при следующем посещении!\n\n"
        "Подробнее у администратора."
    )
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=back_to_menu_keyboard())
    await callback.answer()

# ----- ПОРТФОЛИО -----
@router.callback_query(F.data == "portfolio_menu")
async def portfolio_menu(callback: CallbackQuery):
    await callback.message.edit_text(
        "🖼 *Портфолио работ*\n\nВыберите категорию дизайна:",
        parse_mode="Markdown",
        reply_markup=portfolio_categories_keyboard()
    )
    await callback.answer()

@router.callback_query(F.data.startswith("portfolio_"))
async def portfolio_category(callback: CallbackQuery):
    category_key = callback.data.split("_")[1]
    cat = PORTFOLIO.get(category_key)
    if not cat:
        await callback.answer("Категория не найдена")
        return
    text = f"*{cat['name']}*\n\nНажмите на кнопку, чтобы посмотреть фото:"
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=design_photos_keyboard(category_key))
    await callback.answer()

# ----- ЗАДАТЬ ВОПРОС МАСТЕРУ -----
@router.callback_query(F.data == "ask_question")
async def ask_question_start(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "❓ *Задать вопрос мастеру*\n\nНапишите ваш вопрос, и мы ответим вам в ближайшее время:",
        parse_mode="Markdown",
        reply_markup=None
    )
    await state.set_state(Question.text)
    await callback.answer()

@router.message(Question.text)
async def ask_question_text(message: Message, state: FSMContext):
    question_text = message.text
    user_id = message.from_user.id
    username = message.from_user.username or message.from_user.full_name

    # Сохраняем вопрос (можно в список, но для демо отправим админу)
    if ADMIN_ID:
        admin_text = (
            f"❓ *Новый вопрос от пользователя*\n\n"
            f"👤 {username} (ID: {user_id})\n"
            f"📝 Вопрос:\n{question_text}"
        )
        try:
            await bot.send_message(ADMIN_ID, admin_text, parse_mode="Markdown")
        except:
            pass

    await message.answer(
        "✅ *Ваш вопрос отправлен мастеру!*\n\n"
        "Мы ответим вам в ближайшее время.\n"
        "Вернуться в главное меню: /start",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove()
    )
    await state.clear()

# ----- КОНТАКТЫ -----
@router.callback_query(F.data == "contacts")
async def show_contacts(callback: CallbackQuery):
    text = (
        "📞 *Наши контакты:*\n\n"
        "📍 Адрес: ул. Красоты, 15\n"
        "📱 Телефон: +7 (999) 123-45-67\n"
        "🌐 Instagram: @nailart_studio\n"
        "✉️ Email: hello@nailart.ru\n\n"
        f"Владелец бота (портфолио): [{OWNER_CONTACT}](https://{OWNER_CONTACT})"
    )
    await callback.message.edit_text(text, parse_mode="Markdown", reply_markup=back_to_menu_keyboard())
    await callback.answer()

# ----- АДМИНКА (для демо) -----
@router.message(Command("admin"))
async def admin_panel(message: Message):
    if not appointments:
        await message.answer("📭 *Нет записей*", parse_mode="Markdown")
        return
    text = "*📅 Все записи:*\n\n"
    for app in appointments[-10:]:
        master = MASTERS[app["master_id"]]
        service = SERVICES[app["service_id"]]
        text += (
            f"🔹 #{app['id']} | {app['date']} {app['time']}\n"
            f"👤 {app['username']}\n"
            f"💅 {master['name']} - {service['name']}\n"
            f"📅 Создано: {app['created_at']}\n\n"
        )
    await message.answer(text, parse_mode="Markdown")

# ----- УНИКАЛЬНАЯ ФИШКА: подбор дизайна по фото -----
@router.message(Command("design"))
async def design_command(message: Message, state: FSMContext):
    await message.answer(
        "📸 *Подбор дизайна по фото*\n\n"
        "Отправьте фото вашего маникюра (или желаемого дизайна), и я предложу похожие варианты из нашего портфолио.\n"
        "(Фото не сохраняется, обрабатывается анонимно)",
        parse_mode="Markdown"
    )
    await state.set_state(DesignPhoto.waiting_photo)

@router.message(DesignPhoto.waiting_photo, F.photo)
async def design_photo_received(message: Message, state: FSMContext):
    # Имитация анализа: случайным образом выбираем категорию
    category_keys = list(PORTFOLIO.keys())
    chosen = random.choice(category_keys)
    cat = PORTFOLIO[chosen]
    text = (
        f"🖼 *Похожий дизайн:* {cat['name']}\n\n"
        "Вот примеры из нашего портфолио:"
    )
    # Создаём клавиатуру со ссылками на фото
    builder = InlineKeyboardBuilder()
    for idx, url in enumerate(cat["photos"]):
        builder.button(text=f"Фото {idx+1}", url=url)
    builder.button(text="🏠 Главное меню", callback_data="main_menu")
    await message.answer(text, parse_mode="Markdown", reply_markup=builder.as_markup())
    await state.clear()

@router.message(DesignPhoto.waiting_photo)
async def design_photo_invalid(message: Message):
    await message.answer("Пожалуйста, отправьте фото (изображение).")

# --- ЗАПУСК ---
async def main():
    global bot
    bot = Bot(token=BOT_TOKEN)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())