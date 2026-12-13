import asyncio
import aiosqlite
import logging
from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO)

ADMIN_IDS = [9027390721, 7440881826]
DB_PATH = "bot.db"

TOKEN = "9053411215:AAEPYNw-WTknycwHGB3dwh5BdZ-7Em1VYlw"
CHANNEL_1 = "@gryaznulki_official"
CHANNEL_2 = "@ivanovo_reddit"

bot = Bot(token=TOKEN)
dp = Dispatcher(bot, storage=MemoryStorage())

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, points INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, file_id TEXT, media_type TEXT, caption TEXT, status TEXT DEFAULT 'pending', target_channel TEXT
        );
        """)
        await db.commit()

async def get_user(user_id, username, full_name):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO users (user_id, username, full_name) VALUES (?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name", (user_id, username, full_name))
        await db.commit()
        async with db.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)) as cur: return await cur.fetchone()

async def create_post_db(user_id, file_id, media_type, caption, target_channel):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("INSERT INTO posts (user_id, file_id, media_type, caption, target_channel) VALUES (?, ?, ?, ?, ?)", (user_id, file_id, media_type, caption, target_channel))
        await db.commit(); return cur.lastrowid

async def get_post_db(post_id):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)) as cur: return await cur.fetchone()

async def set_post_status(post_id, status):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE posts SET status = ? WHERE id = ?", (status, post_id))
        await db.commit()

def main_menu():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📝 Предложить пост")], 
        [KeyboardButton(text="📱 Кабинет")]
    ], resize_keyboard=True)

def target_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔥 В Грязнульки", callback_data="target_1")],
        [InlineKeyboardButton(text="🕶 В Реддит", callback_data="target_2")]
    ])

def reddit_type_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Только текст", callback_data="reddit_text")],
        [InlineKeyboardButton(text="🖼 Фото + текст", callback_data="reddit_media")]
    ])

def cancel_kb(): return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="❌ Отмена")]], resize_keyboard=True)

def moderation_kb(post_id):
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Опубликовать", callback_data=f"approve:{post_id}"), 
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{post_id}")
    ]])

class PostStates(StatesGroup):
    waiting_target = State()
    waiting_reddit_type = State()
    waiting_media = State()
    waiting_caption = State()
    waiting_text = State()

@dp.message_handler(commands=['start'], state='*')
async def cmd_start(msg: types.Message, state: FSMContext):
    await state.finish()
    await get_user(msg.from_user.id, msg.from_user.username, msg.from_user.full_name)
    await msg.answer("👋 Привет! Выбери действие:", reply_markup=main_menu(), parse_mode="HTML")

@dp.message_handler(text="📝 Предложить пост", state='*')
async def propose_post(msg: types.Message, state: FSMContext):
    await PostStates.waiting_target.set()
    await msg.answer("Куда будем отправлять пост?", reply_markup=target_kb())

@dp.callback_query_handler(lambda c: c.data.startswith('target_'), state=PostStates.waiting_target)
async def target_chosen(call: types.CallbackQuery, state: FSMContext):
    if call.data == "target_1":
        await state.update_data(target_channel=CHANNEL_1)
        await PostStates.waiting_media.set()
        await call.message.edit_text("📸 Пришли ФОТО или ВИДЕО в <b>Грязнульки</b>:", parse_mode="HTML")
        await call.message.answer("Жду фото:", reply_markup=cancel_kb())
    else:
        await state.update_data(target_channel=CHANNEL_2)
        await PostStates.waiting_reddit_type.set()
        await call.message.edit_text("Что отправим в <b>Реддит</b>?", parse_mode="HTML", reply_markup=reddit_type_kb())
    await call.answer()

@dp.callback_query_handler(lambda c: c.data.startswith('reddit_'), state=PostStates.waiting_reddit_type)
async def reddit_type_chosen(call: types.CallbackQuery, state: FSMContext):
    if call.data == "reddit_text":
        await PostStates.waiting_text.set()
        await call.message.edit_text("✍️ Напиши свою анонимную историю:")
        await call.message.answer("Жду текст:", reply_markup=cancel_kb())
    else:
        await PostStates.waiting_media.set()
        await call.message.edit_text("📸 Пришли ФОТО или ВИДЕО для Реддита:")
        await call.message.answer("Жду фото:", reply_markup=cancel_kb())
    await call.answer()

@dp.message_handler(state=PostStates.waiting_text)
async def got_text(msg: types.Message, state: FSMContext):
    text = msg.text
    async with state.proxy() as data:
        target_channel = data['target_channel']
    await state.finish()
    
    post_id = await create_post_db(msg.from_user.id, None, "text", text, target_channel)
    
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, f"🆕 <b>Анонимная история #{post_id}</b>\nКуда: {target_channel}\n\n{text}", reply_markup=moderation_kb(post_id), parse_mode="HTML")
        except: pass
    await msg.answer("✅ На модерации.", reply_markup=main_menu())

@dp.message_handler(content_types=['photo', 'video'], state=PostStates.waiting_media)
async def got_media(msg: types.Message, state: FSMContext):
    file_id = msg.photo[-1].file_id if msg.photo else msg.video.file_id
    async with state.proxy() as data:
        data['file_id'] = file_id
        data['media_type'] = "photo" if msg.photo else "video"
    await PostStates.waiting_caption.set()
    await msg.answer("✍️ Добавь подпись:")

@dp.message_handler(state=PostStates.waiting_caption)
async def got_caption(msg: types.Message, state: FSMContext):
    caption = msg.text if msg.text != "-" else ""
    async with state.proxy() as data:
        file_id = data['file_id']
        media_type = data['media_type']
        target_channel = data['target_channel']
    await state.finish()
    
    post_id = await create_post_db(msg.from_user.id, file_id, media_type, caption, target_channel)
    author = f"От: {msg.from_user.full_name}"
    
    for admin_id in ADMIN_IDS:
        try:
            if media_type == "photo": 
                await bot.send_photo(admin_id, file_id, caption=f"🆕 <b>Пост #{post_id}</b>\nКуда: {target_channel}\n{author}\n\n{caption}", reply_markup=moderation_kb(post_id), parse_mode="HTML")
            else: 
                await bot.send_video(admin_id, file_id, caption=f"🆕 <b>Пост #{post_id}</b>\nКуда: {target_channel}\n{author}\n\n{caption}", reply_markup=moderation_kb(post_id), parse_mode="HTML")
        except: pass
    await msg.answer(f"✅ На модерации.", reply_markup=main_menu())

@dp.message_handler(text="❌ Отмена", state='*')
async def cancel(msg: types.Message, state: FSMContext):
    await state.finish()
    await msg.answer("Отменено.", reply_markup=main_menu())

@dp.message_handler(text="📱 Кабинет", state='*')
async def cabinet(msg: types.Message):
    user = await get_user(msg.from_user.id, msg.from_user.username, msg.from_user.full_name)
    await msg.answer(f"👤 {user[2]}\n⭐ {user[3]}", parse_mode="HTML")

@dp.callback_query_handler(lambda c: c.data.startswith('approve:'), state='*')
async def approve_post(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])
    post = await get_post_db(post_id)
    if not post or post[5] != "pending": return await call.answer("Уже обработан!", show_alert=True)
    
    target_channel = post[6]
    try:
        if post[3] == "photo": 
            await bot.send_photo(chat_id=target_channel, photo=post[2], caption=(post[4] or ""))
        elif post[3] == "video":
            await bot.send_video(chat_id=target_channel, video=post[2], caption=(post[4] or ""))
        elif post[3] == "text":
            await bot.send_message(chat_id=target_channel, text=f"🕶 <b>Анонимная история</b>\n\n{post[4]}")
        
        await set_post_status(post_id, "approved")
        await call.message.edit_text(call.message.text + "\n\n✅ ОДОБРЕНО", reply_markup=None)
        await call.answer("В канал!")
    except Exception as e:
        print(e)
        await call.answer("Ошибка канала!", reply_markup=None)

@dp.callback_query_handler(lambda c: c.data.startswith('reject:'), state='*')
async def reject_post(call: types.CallbackQuery):
    post_id = int(call.data.split(":")[1])
    post = await get_post_db(post_id)
    if not post or post[5] != "pending": return await call.answer("Уже обработан!", show_alert=True)
    
    await set_post_status(post_id, "rejected")
    await call.message.edit_text(call.message.text + "\n\n❌ ОТКЛОНЕНО", reply_markup=None)
    await call.answer("Отклонено")

async def main():
    await init_db()
    print("✅ Бот запущен! Один бот на два канала (с выбором для Реддита).")
    await dp.start_polling()

if __name__ == "__main__":
    asyncio.run(main())
