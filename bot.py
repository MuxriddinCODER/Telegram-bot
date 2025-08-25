import asyncio
import logging
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
# Импорт CommandStart из конкретного модуля — это более устойчиво к версиям
from aiogram.filters.command import CommandStart
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.context import FSMContext

# ====== Конфигурация ======
API_TOKEN = "8452276872:AAGMc6fb_kUx43fO9fiGzHNQ_bOXFs-ZdjY"
ADMIN_CHAT_ID = 7209973620  # заменить на id админа/чата для уведомлений
# =========================

logging.basicConfig(level=logging.INFO)

# Бот и диспетчер с памятью для FSM
bot = Bot(token=API_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Простое хранилище заказов в памяти: { "YYYY-MM-DD": [ {phone, name, time, user_id}, ... ] }
orders = {}

# FSM состояния
class OrderForm(StatesGroup):
    phone = State()
    name = State()
    date = State()
    time = State()


# ---- ХЕЛПЕРЫ ----
def make_contact_keyboard():
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📲 Отправить номер", request_contact=True)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    return kb


def make_date_keyboard():
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Сегодня"), KeyboardButton(text="📅 Завтра")],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    return kb


def make_new_order_keyboard():
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="➕ Новый заказ")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    return kb


def is_time_valid(timestr: str) -> bool:
    try:
        datetime.strptime(timestr, "%H:%M")
        return True
    except ValueError:
        return False


# ---- ХЭНДЛЕРЫ ----

@dp.message(CommandStart())
async def start_cmd(message: Message, state: FSMContext):
    """
    /start — начало записи. Просим контакт.
    """
    await state.clear()
    await message.answer(
        "👋 Привет! Хочешь записаться к нам?\nПожалуйста, отправь номер телефона для связи.",
        reply_markup=make_contact_keyboard(),
    )
    await state.set_state(OrderForm.phone)


# Обработка контакта (если пользователь отправил contact)
@dp.message(OrderForm.phone, F.contact)
async def phone_contact_handler(message: Message, state: FSMContext):
    phone = message.contact.phone_number
    await state.update_data(phone=phone)

    # Убираем клавиатуру с запросом контакта
    await message.answer("✅ Номер получен. Теперь введите своё имя (например: Иван).", reply_markup=ReplyKeyboardRemove())
    await state.set_state(OrderForm.name)


# Если пользователь ввёл номер текстом
@dp.message(OrderForm.phone)
async def phone_text_handler(message: Message, state: FSMContext):
    text = message.text or ""
    normalized = "".join(ch for ch in text if ch.isdigit() or ch == "+")
    if len(normalized) < 5:
        return await message.answer("❗ Невалидный номер. Пожалуйста, отправьте номер через кнопку 📲 или введите корректный номер.")
    await state.update_data(phone=normalized)
    await message.answer("✅ Номер принят. Теперь введите своё имя (например: Иван).", reply_markup=ReplyKeyboardRemove())
    await state.set_state(OrderForm.name)


@dp.message(OrderForm.name)
async def get_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        return await message.answer("❗ Имя не похоже на корректное. Введите, пожалуйста, ваше имя.")
    await state.update_data(name=name)

    # Показываем кнопки "Сегодня / Завтра" — после выбора клавиатура будет удалена
    await message.answer("📆 Выберите дату: Сегодня или Завтра.", reply_markup=make_date_keyboard())
    await state.set_state(OrderForm.date)


@dp.message(OrderForm.date)
async def get_date(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if text not in ["📅 Сегодня", "📅 Завтра", "Сегодня", "Завтра"]:
        return await message.answer("Пожалуйста, нажмите одну из кнопок: 📅 Сегодня или 📅 Завтра.")

    if "Сегодня" in text:
        date = datetime.now().date()
    else:
        date = (datetime.now() + timedelta(days=1)).date()

    await state.update_data(date=str(date))
    # удаляем клавиатуру — чтобы "кнопки исчезли"
    await message.answer("⏰ Введите желаемое время в формате HH:MM (например 13:00).", reply_markup=ReplyKeyboardRemove())
    await state.set_state(OrderForm.time)


@dp.message(OrderForm.time)
async def get_time(message: Message, state: FSMContext):
    timestr = (message.text or "").strip()
    # Валидация формата времени
    if not is_time_valid(timestr):
        return await message.answer("❗ Неверный формат времени. Введите в формате HH:MM (например 13:00).")

    user_data = await state.get_data()
    date = user_data.get("date")
    phone = user_data.get("phone")
    name = user_data.get("name")
    user_id = message.from_user.id

    # Инициализация списка для этой даты
    if date not in orders:
        orders[date] = []

    # Проверка, занято ли это время
    if any(o["time"] == timestr for o in orders[date]):
        return await message.answer("⛔ Извините, это время уже занято. Пожалуйста, введите другое время.")

    # Сохраняем заказ
    order = {"phone": phone, "name": name, "date": date, "time": timestr, "user_id": user_id}
    orders[date].append(order)

    # Сообщение клиенту с эмодзи и кнопкой "Новый заказ"
    await message.answer(
        f"✅ Отлично, {name}! Вы успешно записаны 🎉\n\n📍 Дата: {date}\n🕒 Время: {timestr}\n📞 Телефон: {phone}\n\nСпасибо — мы вас ждём! 😊",
        reply_markup=make_new_order_keyboard(),
    )

    # Уведомление админу (без клавиатуры)
    admin_text = (
        f"📢 *Новый заказ!*\n\n"
        f"👤 Имя: {name}\n"
        f"📞 Телефон: {phone}\n"
        f"📅 Дата: {date}\n"
        f"⏰ Время: {timestr}\n"
        f"🆔 User id: {user_id}"
    )
    try:
        await bot.send_message(ADMIN_CHAT_ID, admin_text)
    except Exception as e:
        logging.exception("Не удалось отправить сообщение админу: %s", e)

    await state.clear()


# Объединённый обработчик для "Новый заказ" и общего фолбэка
@dp.message()
async def generic_handler(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    # Если пользователь нажал кнопку "Новый заказ" — запускаем процесс заново
    if text in ["➕ Новый заказ", "Новый заказ"]:
        await start_cmd(message, state)
        return

    # Если пользователь не в процессе (state=None) — подсказка
    current = await state.get_state()
    if current is None:
        kb = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="➕ Новый заказ")]],
            resize_keyboard=True,
            one_time_keyboard=True,
        )
        await message.answer("Если хотите записаться — нажмите кнопку ➕ Новый заказ или /start", reply_markup=kb)
    else:
        # Если в процессе — подсказка
        await message.answer("Пожалуйста, следуйте подсказкам бота. Если хотите начать заново — отправьте /start.")


# ---- Точка входа ----
async def main():
    logging.info("Bot started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
