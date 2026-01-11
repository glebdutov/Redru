import asyncio
import aiohttp
import os
import json
from datetime import datetime, timedelta
from dataclasses import dataclass
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
import logging

# ==================== НАСТРОЙКИ ====================
# 🔐 ВСТАВЬТЕ СВОИ КЛЮЧИ ЗДЕСЬ
DEEPSEEK_API_KEY = "sk-0b9d8f6a65d04db28bb015da89db7f2a"  # Получить: platform.deepseek.com/api_keys
TELEGRAM_BOT_TOKEN = "8531711781:AAEpsVFDDYhcH5ny5nq0lNBIvH7dFQbeM4A"        # Получить у @BotFather

# Цена и название подписки
SUBSCRIPTION_PRICE = 259
SUBSCRIPTION_NAME = "PRO"
# Лимиты для бесплатных пользователей
FREE_CHAT_LIMIT = 5
FREE_IMAGE_LIMIT = 2

# ==================== МОДЕЛИ ДАННЫХ ====================
@dataclass
class UserData:
    user_id: int
    is_pro: bool = False
    chat_used: int = 0
    images_used: int = 0
    subscribed_until: datetime = None

class SubscriptionManager:
    """Управление подписками и лимитами (в памяти, для примера)"""
    def __init__(self):
        self.users: dict[int, UserData] = {}
    
    def get_user(self, user_id: int) -> UserData:
        if user_id not in self.users:
            self.users[user_id] = UserData(user_id=user_id)
        return self.users[user_id]
    
    def check_chat_limit(self, user_id: int) -> tuple[bool, int, int]:
        user = self.get_user(user_id)
        if user.is_pro:
            return True, user.chat_used, -1  # -1 означает безлимит
        
        limit = FREE_CHAT_LIMIT
        if user.chat_used >= limit:
            return False, user.chat_used, limit
        user.chat_used += 1
        return True, user.chat_used, limit
    
    def check_image_limit(self, user_id: int) -> tuple[bool, int, int]:
        user = self.get_user(user_id)
        if user.is_pro:
            return True, user.images_used, -1
        
        limit = FREE_IMAGE_LIMIT
        if user.images_used >= limit:
            return False, user.images_used, limit
        user.images_used += 1
        return True, user.images_used, limit
    
    def activate_pro(self, user_id: int, days: int = 30):
        user = self.get_user(user_id)
        user.is_pro = True
        user.subscribed_until = datetime.now() + timedelta(days=days)

# ==================== КЛИЕНТ DEEPSEEK API ====================
class DeepSeekClient:
    """Клиент для работы с DeepSeek API (текстовые ответы)"""
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.deepseek.com/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    
    async def ask(self, prompt: str) -> str:
        """Отправляет запрос к DeepSeek и возвращает ответ"""
        payload = {
            "model": "deepseek-chat",  # Или "deepseek-reasoner" для сложных задач[citation:8]
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 2000,
            "temperature": 0.7
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self.base_url, json=payload, headers=self.headers, timeout=30) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"]
                    else:
                        return f"❌ Ошибка DeepSeek API (код {resp.status})"
        except Exception as e:
            return f"⚠️ Ошибка сети: {str(e)}"

# ==================== КЛИЕНТ ДЛЯ ИЗОБРАЖЕНИЙ (ШАБЛОН) ====================
# ВАЖНО: Вам нужно выбрать нейросеть (например, Leonardo.ai или DALL-E 3)
# и заменить эту заглушку на реальный вызов её API[citation:6][citation:9].
class ImageAIClient:
    """Клиент для генерации изображений (требует доработки)"""
    
    async def generate(self, prompt: str) -> str:
        """
        Эта функция должна:
        1. Отправлять `prompt` в API выбранной нейросети (Nano Banana Pro, DALL-E 3 и т.д.)
        2. Получать сгенерированное изображение
        3. Сохранять его и возвращать путь к файлу или прямую ссылку
        """
        # Пример для Leonardo.ai (требует установки библиотеки и API-ключа)
        # from leonardo_api import LeonardoAI
        # client = LeonardoAI(api_key="ВАШ_КЛЮЧ_LEONARDO")
        # image_url = await client.generate(prompt=prompt)
        # return image_url
        
        # Заглушка
        return "🛠️ Функция генерации изображений настроена не до конца. Подключите API выбранной нейросети."

# ==================== TELEGRAM БОТ ====================
class DeepSeekProBot:
    def __init__(self, token: str, deepseek_key: str):
        self.bot = Bot(token=token)
        self.dp = Dispatcher()
        self.deepseek = DeepSeekClient(deepseek_key)
        self.image_ai = ImageAIClient()  # Пока заглушка
        self.subs = SubscriptionManager()
        
        # Регистрация обработчиков команд
        self.dp.message.register(self.cmd_start, Command(commands=["start", "help"]))
        self.dp.message.register(self.cmd_subscribe, Command(commands=["subscribe", "pro"]))
        self.dp.message.register(self.cmd_stats, Command(commands=["stats", "статистика"]))
        self.dp.message.register(self.handle_text)
        self.dp.callback_query.register(self.handle_callback)
    
    async def cmd_start(self, message: types.Message):
        """Обработка команды /start с красивой клавиатурой"""
        builder = InlineKeyboardBuilder()
        builder.row(
            InlineKeyboardButton(text="💬 Задать вопрос", callback_data="menu_chat"),
            InlineKeyboardButton(text="🎨 Создать картинку", callback_data="menu_image")
        )
        builder.row(
            InlineKeyboardButton(text="⭐ Стать PRO", callback_data="menu_subscribe"),
            InlineKeyboardButton(text="📊 Моя статистика", callback_data="menu_stats")
        )
        
        welcome_text = f"""
🤖 <b>Добро пожаловать в DeepSeek Pro Bot!</b>

Я — ваш умный помощник на базе нейросети DeepSeek[citation:8].
        
<b>Бесплатно:</b>
• 💬 {FREE_CHAT_LIMIT} текстовых запросов
• 🎨 {FREE_IMAGE_LIMIT} генерации изображений

<b>Подписка «{SUBSCRIPTION_NAME}» ({SUBSCRIPTION_PRICE}₽/мес):</b>
• ✅ <b>Безлимитные</b> чаты и картинки
• 🚀 Приоритетная обработка
• 🆕 Доступ к новым функциям первым

Выберите действие или просто напишите мне:
        """
        await message.answer(welcome_text, parse_mode="HTML", reply_markup=builder.as_markup())
    
    async def cmd_subscribe(self, message: types.Message):
        """Информация о подписке и кнопка для оплаты"""
        builder = InlineKeyboardBuilder()
        # ВАЖНО: Здесь должна быть интеграция с платежной системой (ЮKassa, CloudPayments и т.д.)
        # Для примера — просто кнопка с текстом.
        builder.row(InlineKeyboardButton(text=f"💳 Купить подписку «{SUBSCRIPTION_NAME}» — {SUBSCRIPTION_PRICE}₽", callback_data="pay_subscription"))
        builder.row(InlineKeyboardButton(text="🔙 Назад в меню", callback_data="menu_main"))
        
        await message.answer(
            f"<b>Подписка «{SUBSCRIPTION_NAME}»</b>\n\n"
            f"Цена: <b>{SUBSCRIPTION_PRICE} рублей</b> в месяц\n"
            f"После оплаты вам откроются:\n"
            f"• ♾️ Безлимитные текстовые запросы\n"
            f"• ♾️ Безлимитная генерация изображений\n"
            f"• 🚀 Приоритетная скорость ответов\n\n"
            f"<i>Нажмите кнопку ниже для перехода к оплате.</i>",
            parse_mode="HTML",
            reply_markup=builder.as_markup()
        )
    
    async def cmd_stats(self, message: types.Message):
        user = self.subs.get_user(message.from_user.id)
        status = "⭐ <b>PRO-пользователь</b>" if user.is_pro else "🎫 <b>Бесплатный аккаунт</b>"
        limits_text = "Безлимитно ♾️" if user.is_pro else f"{user.chat_used}/{FREE_CHAT_LIMIT} чатов, {user.images_used}/{FREE_IMAGE_LIMIT} картинок"
        
        await message.answer(
            f"<b>Ваша статистика</b>\n\n"
            f"{status}\n"
            f"Использовано: {limits_text}",
            parse_mode="HTML"
        )
    
    async def handle_text(self, message: types.Message):
        """Обработка обычных текстовых сообщений"""
        user_id = message.from_user.id
        user_text = message.text
        
        # Определяем, что хочет пользователь (по ключевым словам или через отдельную логику состояния)
        # Для простоты считаем, что если текст начинается с "нарисуй" или "картинка", то это запрос на изображение.
        if user_text.lower().startswith(('нарисуй', 'картинка', 'image', 'draw')):
            # Проверяем лимит на изображения
            allowed, used, limit = self.subs.check_image_limit(user_id)
            if not allowed:
                await message.answer(
                    f"❌ <b>Лимит исчерпан!</b>\n\n"
                    f"Вы использовали {used} из {limit} генераций картинок.\n"
                    f"Чтобы снять ограничения, оформите подписку <b>«{SUBSCRIPTION_NAME}»</b>.\n"
                    f"Используйте команду /subscribe",
                    parse_mode="HTML"
                )
                return
            
            # Показываем статус генерации
            wait_msg = await message.answer("🔄 <i>Генерирую изображение... Это может занять время.</i>", parse_mode="HTML")
            # Вызываем (пока заглушенную) функцию генерации
            image_result = await self.image_ai.generate(user_text)
            await wait_msg.delete()
            
            # Здесь должен быть код отправки изображения (photo=...)
            # Пока просто выводим текстовый результат
            await message.answer(
                f"<b>Запрос на изображение:</b> {user_text}\n"
                f"<b>Статус:</b> {image_result}\n\n"
                f"🖼️ Использовано генераций: {used}" + (" (безлимит)" if limit == -1 else f" из {limit}"),
                parse_mode="HTML"
            )
        else:
            # Текстовый запрос к DeepSeek
            allowed, used, limit = self.subs.check_chat_limit(user_id)
            if not allowed:
                await message.answer(
                    f"❌ <b>Лимит исчерпан!</b>\n\n"
                    f"Вы использовали {used} из {limit} чат-запросов.\n"
                    f"Чтобы снять ограничения, оформите подписку <b>«{SUBSCRIPTION_NAME}»</b>.\n"
                    f"Используйте команду /subscribe",
                    parse_mode="HTML"
                )
                return
            
            # Показываем статус "печатает"
            await message.bot.send_chat_action(message.chat.id, "typing")
            # Получаем ответ от DeepSeek
            response = await self.deepseek.ask(user_text)
            
            await message.answer(
                f"{response}\n\n"
                f"💬 Использовано запросов: {used}" + (" (безлимит)" if limit == -1 else f" из {limit}"),
                parse_mode="HTML"
            )
    
    async def handle_callback(self, callback: types.CallbackQuery):
        """Обработка нажатий на кнопки"""
        data = callback.data
        
        if data == "menu_chat":
            await callback.message.answer("💬 <b>Режим чата</b>\nПросто напишите ваш вопрос, и я отвечу с помощью DeepSeek.", parse_mode="HTML")
        elif data == "menu_image":
            await callback.message.answer("🎨 <b>Режим генерации изображений</b>\nНапишите, что нарисовать, начиная со слов 'Нарисуй...' или 'Картинка...'.", parse_mode="HTML")
        elif data == "menu_subscribe":
            await self.cmd_subscribe(callback.message)
        elif data == "menu_stats":
            await self.cmd_stats(callback.message)
        elif data == "pay_subscription":
            # ВАЖНО: Здесь должен быть вызов платежной системы.
            # Для примеры просто активируем подписку.
            self.subs.activate_pro(callback.from_user.id, days=30)
            await callback.answer("✅ Подписка активирована! Теперь у вас безлимитный доступ.", show_alert=True)
            await self.cmd_stats(callback.message)
        
        # Убираем "часики" на кнопке
        await callback.answer()
    
    async def run(self):
        """Запуск бота"""
        logging.basicConfig(level=logging.INFO)
        await self.dp.start_polling(self.bot)

# ==================== ЗАПУСК ====================
if __name__ == "__main__":
    # Проверяем, что ключи введены
    if DEEPSEEK_API_KEY == "ВАШ_КЛЮЧ_DEEPSEEK_API":
        print("❌ Ошибка: Замените 'DEEPSEEK_API_KEY' на ваш настоящий ключ от DeepSeek[citation:8].")
    elif TELEGRAM_BOT_TOKEN == "ВАШ_ТОКЕН_БОТА":
        print("❌ Ошибка: Замените 'TELEGRAM_BOT_TOKEN' на токен, полученный от @BotFather.")
    else:
        print("🤖 Бот запускается...")
        bot = DeepSeekProBot(TELEGRAM_BOT_TOKEN, DEEPSEEK_API_KEY)
        asyncio.run(bot.run())