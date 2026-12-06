import os, asyncio, logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
import yt_dlp
from google import genai

BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_KEY")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@ma_xalla")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
ai_client = genai.Client(api_key=GEMINI_KEY)

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Video yuklash"), KeyboardButton(text="Musiqa qidirish")],
        [KeyboardButton(text="AI yordamchi"), KeyboardButton(text="Do'stlarni taklif qilish")]
    ],
    resize_keyboard=True
)

async def is_subscribed(user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return True

def sub_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Kanalga obuna bo'lish", url=f"https://t.me{CHANNEL_ID.lstrip('@')}")],
        [InlineKeyboardButton(text="Obunani tekshirish", callback_data="check_sub")]
    ])

@dp.message(CommandStart())
async def start_cmd(message: types.Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer("Xizmatdan foydalanish uchun avval Raqamli Kapital kanaliga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    await message.answer("Raqamli Kapital rasmiy tizimiga xush kelibsiz.\n\nInstagram, TikTok yoki YouTube havolasini yuboring, qo'shiq nomini yozing yoki menyudan kerakli bo'limni tanlang.", reply_markup=main_menu)

@dp.callback_query(F.data == "check_sub")
async def check_sub_cb(call: types.CallbackQuery):
    if await is_subscribed(call.from_user.id):
        await call.message.delete()
        await call.message.answer("Obuna tasdiqlandi. Endi barcha xizmatlardan bepul foydalanishingiz mumkin.", reply_markup=main_menu)
    else:
        await call.answer("Siz hali kanalga obuna bo'lmadingiz.", show_alert=True)

@dp.message(F.text == "Video yuklash")
async def btn_video(message: types.Message):
    await message.answer("Instagram, TikTok yoki YouTube havolasini (ssilkasini) yuboring. Video va uning audiotreki yuklab beriladi.")

@dp.message(F.text == "Musiqa qidirish")
async def btn_music(message: types.Message):
    await message.answer("Qo'shiq nomi yoki ijrochi ismini yozing, tizim uni topib yuklab beradi.")

@dp.message(F.text == "AI yordamchi")
async def btn_ai(message: types.Message):
    await message.answer("Savolingizni yoki topshirig'ingizni yozing, Sun'iy Intellekt darhol javob beradi.")

@dp.message(F.text == "Do'stlarni taklif qilish")
async def btn_ref(message: types.Message):
    me = await bot.get_me()
    link = f"https://t.me{me.username}?start={message.from_user.id}"
    await message.answer(f"Do'stlaringizni taklif qilish uchun shaxsiy havolangiz:\n{link}")

@dp.message(F.text.startswith("http"))
async def handle_link(message: types.Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer("Davom etish uchun avval kanalga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    wait_msg = await message.answer("Media fayl yuklanmoqda, kuting...")
    uid = message.from_user.id
    v_file = f"vid_{uid}.mp4"
    a_file = f"aud_{uid}.mp3"
    try:
        ydl_opts = {"format": "best[ext=mp4]/best", "outtmpl": v_file, "quiet": True, "max_filesize": 45000000}
        await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(ydl_opts).download([message.text.strip()]))
        if os.path.exists(v_file):
            await message.answer_video(FSInputFile(v_file), caption="Raqamli Kapital media xizmati orqali yuklandi.")
            os.system(f"ffmpeg -i {v_file} -vn -ab 128k -ar 44100 -y {a_file} -loglevel quiet")
            if os.path.exists(a_file):
                await message.answer_audio(FSInputFile(a_file), caption="Videoning audiotreki (MP3)")
    except Exception:
        await message.answer("Ushbu havoladan faylni yuklab bo'lmadi. Havola ochiq ekanini tekshiring.")
    finally:
        await wait_msg.delete()
        for f in [v_file, a_file]:
            if os.path.exists(f): os.remove(f)

@dp.message(F.text)
async def handle_text(message: types.Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer("Davom etish uchun avval kanalga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    wait_msg = await message.answer("So'rov qayta ishlanmoqda...")
    try:
        resp = await asyncio.to_thread(
            ai_client.models.generate_content,
            model="gemini-2.5-flash",
            contents=f"Foydalanuvchiga o'zbek tilida jiddiy, aniq va emodzilarsiz javob ber: {message.text}"
        )
        await message.answer(resp.text)
    except Exception:
        await message.answer("Hozircha javob berish imkoni bo'lmadi, birozdan so'ng urinib ko'ring.")
    finally:
        await wait_msg.delete()

async def main():
    logging.basicConfig(level=logging.INFO)
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
      
