import os
import re
import asyncio
import logging
import uuid
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardMarkup, InlineKeyboardButton,
    FSInputFile, ReplyKeyboardMarkup, KeyboardButton
)
from google import genai
import yt_dlp
from shazamio import Shazam

# =====================================================================
# ASOSIY SOZLAMALAR
# =====================================================================
BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY")

# Majburiy obuna uchun kanalingiz username'ini yozing (masalan: "@mening_kanalim")
# Hozircha bo'sh qoldirsangiz, majburiy obuna o'chiq turadi:
KANAL_USERNAME = ""
# =====================================================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Gemini AI mijozini sozlash
ai_client = genai.Client(api_key=GEMINI_API_KEY.strip()) if GEMINI_API_KEY else None

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Vaqtinchalik xotira (video sarlavhalari va qidiruv natijalari uchun)
video_metadata = {}
search_cache = {}

# Pastki asosiy menyu
main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🎵 Qo'shiq qidirish"), KeyboardButton(text="🤖 AI Suhbatdosh")],
        [KeyboardButton(text="📥 Video yuklash"), KeyboardButton(text="ℹ️ Qo'llanma")]
    ],
    resize_keyboard=True
)

# Majburiy obunani tekshirish funksiyasi
async def check_subscription(user_id: int) -> bool:
    if not KANAL_USERNAME:
        return True
    try:
        member = await bot.get_chat_member(chat_id=KANAL_USERNAME, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception as e:
        logging.error(f"Obuna tekshirishda xato (bot kanalda admin emas): {e}")
        return True

async def ask_to_subscribe(message: types.Message):
    channel_url = f"https://t.me{KANAL_USERNAME.lstrip('@')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Kanalga obuna bo'lish", url=channel_url)],
        [InlineKeyboardButton(text="✅ Obuna bo'ldim (Tekshirish)", callback_data="check_sub")]
    ])
    await message.answer(
        f"⚠️ <b>Botdan to'liq foydalanish uchun avval rasmiy kanalimizga obuna bo'ling:</b>\n👉 {KANAL_USERNAME}",
        parse_mode="HTML",
        reply_markup=kb
    )

@dp.callback_query(F.data == "check_sub")
async def callback_check_sub(callback: types.CallbackQuery):
    if await check_subscription(callback.from_user.id):
        await callback.message.delete()
        await callback.message.answer("✅ <b>Rahmat! Obuna tasdiqlandi.</b> Endi botdan bemalol foydalanishingiz mumkin!", parse_mode="HTML", reply_markup=main_menu)
    else:
        await callback.answer("❌ Siz hali kanalga obuna bo'lmadingiz!", show_alert=True)

# 1. /start buyrug'i
@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    if not await check_subscription(message.from_user.id):
        await ask_to_subscribe(message)
        return

    bot_info = await bot.get_me()
    text = (
        f"👋 Assalomu alaykum, <b>{message.from_user.first_name}</b>!\n\n"
        f"Men <b>@{bot_info.username}</b> — universal AI suhbatdosh va professional media-botman.\n\n"
        "🌟 <b>Imkoniyatlarim:</b>\n"
        "📥 <b>Video yuklash:</b> Instagram, TikTok, YouTube Shorts, Pinterest havolasini tashlang — suv belgisiz yuklayman.\n"
        "🎧 <b>Dunyo va O'zbek musiqalari:</b> Istalgan qo'shiq nomini yozing — eng sifatli variantlarini topib beraman.\n"
        "🎵 <b>Videodan musiqa:</b> Yuklangan videodan ham <i>qisqa</i>, ham <i>to'liq</i> musiqani ajratib beraman.\n"
        "🤖 <b>Aqlli AI Suhbatdosh:</b> Har qanday savolingizni yozing — xuddi tirik mutaxassisdek javob beraman!"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=main_menu)
    # Menyu tugmalari
@dp.message(F.text == "🎵 Qo'shiq qidirish")
async def menu_music(message: types.Message):
    await message.answer(
        "🎧 <b>Qaysi qo'shiqni qidiramiz?</b>\n\n"
        "Qo'shiq nomi yoki ijrochisini oldiga <b>#</b> yoki <b>Musiqa:</b> qo'shib yozing (yoki shunchaki qo'shiq nomini yozing).\n"
        "<i>Masalan:</i> <code>Musiqa: Konsta - Odamlar nima deydi</code>\n"
        "<i>Yoki:</i> <code>Musiqa: Jaloliddin Ahmadaliyev</code>",
        parse_mode="HTML"
    )

@dp.message(F.text == "🤖 AI Suhbatdosh")
async def menu_ai(message: types.Message):
    await message.answer(
        "🤖 <b>Sun'iy Intellekt (AI) rejimi faol!</b>\n\n"
        "Menga istalgan savolingizni yozing: darslar, biznes, tarjima, maslahat yoki shunchaki suhbat — barchasiga batafsil javob beraman!",
        parse_mode="HTML"
    )

@dp.message(F.text == "📥 Video yuklash")
async def menu_video(message: types.Message):
    await message.answer(
        "📥 <b>Video yuklash uchun havola yuboring!</b>\n\n"
        "Qo'llab-quvvatlanadi: <b>Instagram (Reels/Post), TikTok, YouTube Shorts, Pinterest</b>.\n"
        "Havolani tashlashingiz bilan videoni suv belgisiz yuklab beraman.",
        parse_mode="HTML"
    )

@dp.message(F.text == "ℹ️ Qo'llanma")
async def menu_help(message: types.Message):
    bot_info = await bot.get_me()
    await message.answer(
        f"📌 <b>@{bot_info.username} dan foydalanish qoidalari:</b>\n\n"
        "1️⃣ <b>Video yuklash:</b> Istalgan ijtimoiy tarmoqdan video havolasini yuboring.\n"
        "2️⃣ <b>Videodagi musiqa:</b> Video yuklangach, ostidagi 2 ta tugmadan birini bosing.\n"
        "3️⃣ <b>Global musiqa qidirish:</b> <code>Musiqa: qo'shiq nomi</code> deb yozing — 5 ta variant chiqadi, o'zingizga yoqqanini tanlaysiz.\n"
        "4️⃣ <b>AI Yordamchi:</b> Oddiy savol yozing — AI darhol javob beradi.",
        parse_mode="HTML"
    )

# 2. Havola yuborilganda video yuklash
@dp.message(F.text.regexp(r'(https?://\S+)'))
async def handle_video_link(message: types.Message):
    if not await check_subscription(message.from_user.id):
        await ask_to_subscribe(message)
        return

    url_match = re.search(r'(https?://\S+)', message.text.strip())
    url = url_match.group(1)
    status_msg = await message.answer("⏳ <b>Video yuklanmoqda, biroz kuting...</b>", parse_mode="HTML")

    file_id = str(uuid.uuid4())[:8]
    video_path = os.path.join(DOWNLOAD_DIR, f"{file_id}.mp4")

    ydl_opts = {
        'format': 'best[ext=mp4]/best',
        'outtmpl': video_path,
        'quiet': True,
        'no_warnings': True,
        'max_filesize': 50 * 1024 * 1024,
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36'
        }
    }

    try:
        loop = asyncio.get_event_loop()

        def download_video():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(url, download=True)

        info = await loop.run_in_executor(None, download_video)

        if not os.path.exists(video_path):
            await status_msg.edit_text("❌ Videoni yuklab bo'lmadi. Profil yopiq yoki video hajmi 50MB dan katta.")
            return

        # Video ichidagi barcha mumkin bo'lgan musiqa/sarlavha ma'lumotlarini saqlaymiz
        track = info.get('track') or ""
        artist = info.get('artist') or info.get('creator') or ""
        title = info.get('title') or ""
        desc = info.get('description') or ""

        if track:
            meta_query = f"{artist} - {track}".strip(" -")
        elif title and "Video by" not in title and "Instagram" not in title:
            meta_query = title[:70]
        else:
            meta_query = desc[:70]

        video_metadata[file_id] = meta_query.strip()
        bot_info = await bot.get_me()
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🎵 Videodagi musiqa (Qisqa)", callback_data=f"short_{file_id}"),
                InlineKeyboardButton(text="🎧 To'liq musiqani topish", callback_data=f"full_{file_id}")
            ]
        ])

        video_file = FSInputFile(video_path)
        await message.answer_video(
            video=video_file,
            caption=f"📥 @{bot_info.username} orqali yuklandi",
            reply_markup=keyboard
        )
        await status_msg.delete()

    except Exception as e:
        logging.error(f"Video yuklashda xato: {e}")
        await status_msg.edit_text("❌ Videoni yuklashda xatolik yuz berdi. Havola to'g'riligini tekshiring.")

# 3. Videodan QISQA yoki TO'LIQ musiqa olish
@dp.callback_query(F.data.startswith(("short_", "full_")))
async def handle_music_extract(callback: types.CallbackQuery):
    action, file_id = callback.data.split("_", 1)
    video_path = os.path.join(DOWNLOAD_DIR, f"{file_id}.mp4")
    short_audio_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_short.mp3")

    if not os.path.exists(video_path):
        await callback.answer("⚠️ Bu video xotiradan tozalangan. Havolani qayta yuboring.", show_alert=True)
        return

    await callback.answer("⏳ Musiqa tayyorlanmoqda...")
    wait_msg = await callback.message.answer("🎵 <b>Musiqa ajratilmoqda...</b>", parse_mode="HTML")

    try:
        if not os.path.exists(short_audio_path):
            process = await asyncio.create_subprocess_exec(
                "ffmpeg", "-i", video_path, "-vn", "-ab", "192k", "-ar", "44100", "-y", short_audio_path,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL
            )
            await process.communicate()

        bot_info = await bot.get_me()

        if action == "short":
            audio_file = FSInputFile(short_audio_path, filename="Videodagi_musiqa.mp3")
            await callback.message.answer_audio(
                audio=audio_file,
