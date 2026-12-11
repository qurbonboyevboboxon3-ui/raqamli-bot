import os
import asyncio
import logging
import uuid
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from google import genai
import yt_dlp
from shazamio import Shazam

BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

ai_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    bot_info = await bot.get_me()
    text = (
        f"👋 Assalomu alaykum, <b>{message.from_user.first_name}</b>!\n\n"
        f"Men <b>@{bot_info.username}</b> — aqlli media va AI yordamchiman.\n\n"
        "🚀 <b>Nimalar qila olaman?</b>\n"
        "📥 <b>Video yuklash:</b> Instagram, TikTok, YouTube Shorts havolasini yuboring — suv belgisiz yuklab beraman.\n"
        "🎵 <b>Musiqa topish:</b> Yuklangan videodan ham <i>qisqa</i>, ham <i>to'liq</i> musiqani topib beraman.\n"
        "🔎 <b>Qo'shiq qidirish:</b> Qo'shiq nomi yoki ijrochisini yozing (masalan: <code>Musiqa: Konsta - Odamlar nima deydi</code>).\n"
        "🤖 <b>AI Suhbatdosh:</b> Istalgan savolingizni yozing — aqlli javob beraman!"
    )
    await message.answer(text, parse_mode="HTML")

@dp.message(F.text.regexp(r'(https?://\S+)'))
async def handle_video_link(message: types.Message):
    url = message.text.strip()
    status_msg = await message.answer("⏳ <b>Video yuklanmoqda, biroz kuting...</b>", parse_mode="HTML")
    
    file_id = str(uuid.uuid4())[:8]
    video_path = os.path.join(DOWNLOAD_DIR, f"{file_id}.mp4")

    ydl_opts = {
        'format': 'best[ext=mp4]/best',
        'outtmpl': video_path,
        'quiet': True,
        'no_warnings': True,
        'max_filesize': 50 * 1024 * 1024,
    }

    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).download([url]))

        if not os.path.exists(video_path):
            await status_msg.edit_text("❌ Videoni yuklab bo'lmadi. Havola yopiq profilga tegishli yoki hajmi 50MB dan katta.")
            return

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
        await status_msg.edit_text("❌ Xatolik yuz berdi. Boshqa havola yuborib ko'ring.")

@dp.callback_query(F.data.startswith(("short_", "full_")))
async def handle_music_extract(callback: types.CallbackQuery):
    action, file_id = callback.data.split("_", 1)
    video_path = os.path.join(DOWNLOAD_DIR, f"{file_id}.mp4")
    short_audio_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_short.mp3")

    if not os.path.exists(video_path):
        await callback.answer("⚠️ Kechirasiz, bu video server xotirasidan o'chirilgan. Havolani qayta yuboring.", show_alert=True)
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
                caption=f"🎵 Videodagi asl musiqa | @{bot_info.username}"
            )
            await wait_msg.delete()

        elif action == "full":
            await wait_msg.edit_text("🔍 <b>Shazam orqali qo'shiq nomi aniqlanmoqda...</b>", parse_mode="HTML")
            shazam = Shazam()
            out = await shazam.recognize(short_audio_path)

            if not out or 'track' not in out:
                await wait_msg.edit_text("😔 Kechirasiz, Shazam bu videodagi musiqani aniqlay olmadi.")
                return

            title = out['track']['title']
            subtitle = out['track']['subtitle']
            full_query = f"{subtitle} - {title}"

            await wait_msg.edit_text(f"✅ Topildi: <b>{full_query}</b>\n⬇️ To'liq varianti yuklanmoqda...", parse_mode="HTML")
            await download_and_send_full_music(callback.message, full_query, file_id, wait_msg)

    except Exception as e:
        logging.error(f"Musiqa ajratishda xato: {e}")
        await wait_msg.edit_text("❌ Musiqani ajratishda xatolik yuz berdi.")

async def download_and_send_full_music(message: types.Message, query: str, file_id: str, wait_msg: types.Message):
    full_audio_template = os.path.join(DOWNLOAD_DIR, f"{file_id}_full.%(ext)s")
    final_mp3_path = os.path.join(DOWNLOAD_DIR, f"{file_id}_full.mp3")

    ydl_opts = {
        'format': 'bestaudio/best',
        'default_search': 'ytsearch1',
        'outtmpl': full_audio_template,
        'noplaylist': True,
        'quiet': True,
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
    }

    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).download([query]))

        if os.path.exists(final_mp3_path):
            bot_info = await bot.get_me()
            audio_file = FSInputFile(final_mp3_path, filename=f"{query}.mp3")
            await message.answer_audio(
                audio=audio_file,
                title=query,
                caption=f"🎧 To'liq musiqa | @{bot_info.username}"
            )
            await wait_msg.delete()
            os.remove(final_mp3_path)
        else:
            await wait_msg.edit_text("❌ Qo'shiqning to'liq faylini yuklab bo'lmadi.")
    except Exception as e:
        logging.error(f"To'liq musiqa yuklashda xato: {e}")
        await wait_msg.edit_text("❌ Qo'shiqni yuklashda xatolik yuz berdi.")

@dp.message(F.text)
async def handle_text_and_ai(message: types.Message):
    text = message.text.strip()

    if text.lower().startswith(("musiqa:", "qo'shiq:", "music:")):
        query = text.split(":", 1)[1].strip()
        if not query:
            await message.answer("✍️ Qo'shiq nomini yozing. Masalan: <code>Musiqa: Konsta - Havo</code>", parse_mode="HTML")
            return
        wait_msg = await message.answer(f"🔍 <b>{query}</b> qidirilmoqda...", parse_mode="HTML")
        await download_and_send_full_music(message, query, str(uuid.uuid4())[:8], wait_msg)
        return

    if not ai_client:
        await message.answer("⚠️ AI rejimi hozircha sozlanmagan (GEMINI_API_KEY kiritilmagan).")
        return

    await bot.send_chat_action(chat_id=message.chat.id, action="typing")
    try:
        response = ai_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=f"Foydalanuvchiga o'zbek tilida, samimiy, qisqa va aniq javob ber:\n\n{text}"
        )
        await message.answer(response.text)
    except Exception as e:
        logging.error(f"Gemini AI xatosi: {e}")
        await message.answer("😔 Hozir AI javob bera olmayapti, birozdan keyin qayta urinib ko'ring.")

async def health_check(request):
    return web.Response(text="Bot 100% ishlayapti!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    await start_web_server()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
