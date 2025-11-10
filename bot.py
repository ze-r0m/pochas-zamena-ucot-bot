import os
import logging
from dotenv import load_dotenv
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove

from questions import QUESTIONS_TREE

# Словарь для хранения текущего состояния и истории ответов
# {chat_id: {'current_node': ID узла, 'history': [(вопрос_текст, ответ_текст), ...], 'state_type': 'inline'/'reply'} }
user_states = {}

# --- 2. НАСТРОЙКА БОТА И ЛОГИРОВАНИЕ ---
load_dotenv()
TOKEN = os.getenv("TOKEN")

if not TOKEN:
    raise SystemExit("Ошибка: TOKEN не найден в файле .env.")

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(TOKEN, parse_mode='HTML')


# --- 3. ФУНКЦИИ ДЛЯ КЛАВИАТУРЫ И ФОРМАТИРОВАНИЯ ---

def create_start_choice_markup():
    markup = InlineKeyboardMarkup()
    markup.row(InlineKeyboardButton("⏰ Почасовка /👶 Отпуск по уходу за ребенком", callback_data="choice:HOURLY_START"))
    markup.row(InlineKeyboardButton("🔄 Замена /🤰 Больничный в связи с родами", callback_data="choice:REPLACEMENT_START"))
    return markup


def create_reply_yes_no_markup():
    """Создает Reply-клавиатуру с кнопками 'Да' и 'Нет'."""
    markup = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    markup.row(KeyboardButton("✅ Да"), KeyboardButton("❌ Нет"))
    return markup

def format_history_text(history):
    """
    Форматирует историю ответов согласно новым требованиям.
    - Первый пункт (раздел) - КАПСОМ.
    - Галочка/Крестик после вопроса.
    """
    history_str = ""
    for i, (q_text, a_text) in enumerate(history):
        if i == 0:
            # Первый пункт - это выбор раздела, выделяем КАПСОМ
            section_name = a_text.upper()
            history_str += f"{section_name}"
        else:
            # Последующие пункты
            icon = "✅" if "Да" in a_text else "❌"
            history_str += f"\n\n{q_text}\n {icon}{a_text}\n"

    return history_str


# --- 4. ОБРАБОТЧИКИ СООБЩЕНИЙ ---

@bot.message_handler(commands=['start', 'help'])
def start_quiz(message):
    chat_id = message.chat.id

    # Сброс и инициализация состояния
    user_states[chat_id] = {
        'current_node': "START_CHOICE",
        'history': [],
        'state_type': 'inline' # Ожидаем ответ через Inline-кнопку
    }

    current_step = QUESTIONS_TREE["START_CHOICE"]

    logger.info(f"Начат опрос для {chat_id}")

    # Отправляем первое сообщение, убирая Reply-клавиатуру, если она была активна
    bot.send_message(
        chat_id,
        current_step['text'],
        reply_markup=create_start_choice_markup()
    )


# Обработчик текста для Reply-кнопок ('Да'/'Нет')
@bot.message_handler(func=lambda message: message.text in ["✅ Да", "❌ Нет"], content_types=['text'])
def handle_reply_answer(message):
    chat_id = message.chat.id

    if chat_id not in user_states or user_states[chat_id].get('state_type') != 'reply':
        # Игнорируем ответ, если не ждали его
        bot.send_message(chat_id, "Пожалуйста, начните опрос с команды /start.")
        return

    user_data = user_states[chat_id]
    current_id = user_data['current_node']
    current_question = QUESTIONS_TREE.get(current_id)

    if not current_question or 'text' not in current_question:
        bot.send_message(chat_id, "Ошибка контекста. Пожалуйста, начните с /start.", reply_markup=ReplyKeyboardRemove())
        user_states[chat_id] = None
        return

    # 1. Определяем ответ и следующий узел
    answer_text = message.text.replace('✅ ', '').replace('❌ ', '')
    answer_type = 'yes' if 'Да' in message.text else 'no'
    next_id = current_question.get(answer_type)
    next_step = QUESTIONS_TREE.get(next_id)

    # 2. Сохраняем историю
    user_data['history'].append((current_question['text'], answer_text))
    user_data['current_node'] = next_id

    # 3. Обработка перехода
    process_next_step(chat_id, user_data, next_step, next_id, current_question)


# Обработчик текста, который не является командой или ответом 'Да/Нет'
@bot.message_handler(func=lambda message: True, content_types=['text'])
def handle_irrelevant_text(message):
    chat_id = message.chat.id

    if chat_id in user_states and user_states[chat_id] is not None:
        # Если опрос активен, просим использовать кнопки
        if user_states[chat_id].get('state_type') == 'reply':
            bot.send_message(chat_id, "Пожалуйста, используйте кнопки 'Да' или 'Нет' для ответа!")
        else: # Inline-клавиатура (только в начале)
            bot.send_message(chat_id, "Пожалуйста, выберите один из предложенных вариантов выше!")
    else:
        # Если опрос не активен
        bot.send_message(chat_id, "Чтобы начать работу, введите команду /start.", reply_markup=ReplyKeyboardRemove())


# --- 5. ОБРАБОТЧИК НАЖАТИЙ КНОПОК (ИНЛАЙН - ТОЛЬКО ДЛЯ СТАРТА) ---

@bot.callback_query_handler(func=lambda call: call.data.startswith('choice:'))
def callback_query_start(call):
    chat_id = call.message.chat.id

    try:
        _, next_id = call.data.split(':')
    except ValueError:
        bot.answer_callback_query(call.id, "Неизвестная команда.")
        return

    if chat_id not in user_states or user_states[chat_id].get('current_node') != "START_CHOICE":
        bot.answer_callback_query(call.id, "Начните с /start.")
        return

    user_data = user_states[chat_id]
    next_step = QUESTIONS_TREE.get(next_id)

    # 1. Фиксируем выбор в истории
    answer_text = "⏰ Почасовка /👶 Отпуск по уходу за ребенком" if next_id == "HOURLY_START" else "🔄 Замена /🤰 Больничный в связи с родами"
    user_data['history'].append(("Выбран раздел", answer_text))

    # 2. Убираем Inline-клавиатуру (редактируем стартовое сообщение)
    bot.edit_message_reply_markup(
        chat_id=chat_id,
        message_id=call.message.message_id,
        reply_markup=None
    )

    # 3. Обработка перехода
    user_data['current_node'] = next_id
    process_next_step(chat_id, user_data, next_step, next_id, None, is_inline_start=True)

    bot.answer_callback_query(call.id)


# --- 6. ЕДИНАЯ ЛОГИКА ПЕРЕХОДА И ОТПРАВКИ СООБЩЕНИЙ ---

def process_next_step(chat_id, user_data, next_step, next_id, current_question=None, is_inline_start=False):
    """Обрабатывает переход к следующему шагу или завершение опроса."""

    history_text = format_history_text(user_data['history'])

    if next_step and "final_message" in next_step:
        # **КОНЕЦ ВЕТКИ (Финальное сообщение или Инструкция)**

        # Полное финальное сообщение
        final_text = f"{history_text}\n\n" + \
                     f"Ваши дальнейшие действия:\n\n{next_step['final_message']}"

        # Отправляем финальное сообщение и убираем Reply-клавиатуру
        bot.send_message(
            chat_id,
            final_text,
            reply_markup=ReplyKeyboardRemove()
        )

        user_states[chat_id] = None # Сбрасываем состояние
        logger.info(f"Опрос завершен для {chat_id}. Результат: {next_id}")

    elif next_step and "text" in next_step:
        # **ПЕРЕХОД К СЛЕДУЮЩЕМУ ВОПРОСУ**
        user_data['state_type'] = 'reply' # Ожидаем ответ через Reply-кнопку

        # Форматируем текст (история + текущий вопрос)
        # Отделяем историю от текущего вопроса пустой строкой
        new_text = f"{history_text}\n" + \
                   f"{next_step['text']}"

        # Отправляем новое сообщение с Reply-клавиатурой
        bot.send_message(
            chat_id,
            new_text,
            reply_markup=create_reply_yes_no_markup()
        )
        logger.info(f"Пользователь {chat_id} перешел на вопрос: {next_id}")

    else:
        # Ошибка
        bot.send_message(chat_id, "Произошла внутренняя ошибка в структуре вопросов. Попробуйте снова: /start.", reply_markup=ReplyKeyboardRemove())
        user_states[chat_id] = None


# --- 7. ЗАПУСК ---

if __name__ == "__main__":
    try:
        logger.info("Бот запускается в режиме long polling...")
        bot.infinity_polling(timeout=20, long_polling_timeout=5)
    except Exception as e:
        logger.exception("Критическая ошибка при запуске бота: %s", e)