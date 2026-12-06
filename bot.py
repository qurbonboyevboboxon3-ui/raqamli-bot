import os, asyncio, logging
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
import yt_dlp
from google import genai

BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_KEY")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@ma_xalla")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
ai_client = genai.Client(api_key=GEMINI_KEY)

user_mode = {}
users_db = set()
referrals = {}
admin_id = None
search_cache = {}

main_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Video yuklash"), KeyboardButton(text="Musiqa qidirish")],
        [KeyboardButton(text="AI yordamchi"), KeyboardButton(text="Shaxsiy kabinet")],
        [KeyboardButton(text="Do'stlarni taklif qilish")]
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
async def start_cmd(message: types.Message, command: CommandObject):
    global admin_id
    uid = message.from_user.id
    is_new = uid not in users_db
    users_db.add(uid)
    if admin_id is None:
        admin_id = uid
    if is_new and command.args and command.args.isdigit():
        ref_id = int(command.args)
        if ref_id != uid:
            referrals[ref_id] = referrals.get(ref_id, 0) + 1
    user_mode[uid] = "ai"
    if not await is_subscribed(uid):
        await message.answer("Xizmatdan foydalanish uchun avval Raqamli Kapital kanaliga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    await message.answer(
        "Raqamli Kapital rasmiy tizimiga xush kelibsiz.\n\n"
        "Imkoniyatlar:\n"
        "- Instagram, TikTok, YouTube va Pinterest havolasidan video hamda audio yuklash\n"
        "- Jahon, turk, arab va o'zbek musiqalarining original MP3 nusxasini topish\n"
        "- Sun'iy Intellekt bilan matn, rasm va ovozli xabar orqali muloqot",
        reply_markup=main_menu
    )

@dp.message(Command("admin"))
async def admin_cmd(message: types.Message):
    if message.from_user.id != admin_id:
        return
    user_mode[message.from_user.id] = "broadcast"
    await message.answer(
        f"Boshqaruv paneli.\n"
        f"Faol foydalanuvchilar soni: {len(users_db)} nafar.\n\n"
        f"Barcha foydalanuvchilarga xabar yuborish uchun matnni yozing (bekor qilish uchun /start bosing)."
    )

@dp.callback_query(F.data == "check_sub")
async def check_sub_cb(call: types.CallbackQuery):
    if await is_subscribed(call.from_user.id):
        await call.message.delete()
        await call.message.answer("Obuna tasdiqlandi. Barcha xizmatlar ochildi.", reply_markup=main_menu)
    else:
        await call.answer("Siz hali kanalga obuna bo'lmadingiz.", show_alert=True)

@dp.message(F.text == "Video yuklash")
async def btn_video(message: types.Message):
    user_mode[message.from_user.id] = "video"
    await message.answer("Instagram, TikTok, YouTube yoki Pinterest havolasini yuboring. Video asl sifatda yuklanadi va undagi to'liq musiqani topish tugmasi taqdim etiladi.")

@dp.message(F.text == "Musiqa qidirish")
async def btn_music(message: types.Message):
    user_mode[message.from_user.id] = "music"
    await message.answer("Istalgan qo'shiq nomi yoki ijrochi ismini yozing (jahon, turk, arab, rus yoki o'zbek musiqalari). Tizim 5 ta original variantni chiqaradi.")

@dp.message(F.text == "AI yordamchi")
async def btn_ai(message: types.Message):
    user_mode[message.from_user.id] = "ai"
    await message.answer("Savolingizni yozing, rasm yuboring yoki ovozli xabar qoldiring. Sun'iy Intellekt tahlil qilib javob beradi.")

@dp.message(F.text == "Shaxsiy kabinet")
async def btn_profile(message: types.Message):
    uid = message.from_user.id
    ref_count = referrals.get(uid, 0)
    await message.answer(
        f"Shaxsiy kabinet\n\n"
        f"Foydalanuvchi ID: {uid}\n"
        f"Taklif qilingan do'stlar soni: {ref_count} nafar\n"
        f"Tarif: Cheksiz bepul foydalanish"
    )

@dp.message(F.text == "Do'stlarni taklif qilish")
async def btn_ref(message: types.Message):
    me = await bot.get_me()
    link = f"https://t.me{me.username}?start={message.from_user.id}"
    await message.answer(f"Do'stlaringizni taklif qilish uchun shaxsiy havolangiz:\n{link}")

async def search_music_list(message: types.Message, query: str):
    wait_msg = await message.answer("Musiqa bazasidan qidirilmoqda...")
    try:
        ydl_opts = {"quiet": True, "extract_flat": True, "default_search": "ytsearch5"}
        info = await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(query, download=False))
        entries = info.get("entries", [])[:5]
        if not entries:
            await message.answer("Hech narsa topilmadi. Qo'shiq nomini boshqacha yozib ko'ring.")
            return
        buttons = []
        for idx, item in enumerate(entries):
            vid_id = item.get("id")
            title = (item.get("title") or "Musiqa")[:45]
            search_cache[vid_id] = title
            buttons.append([InlineKeyboardButton(text=f"{idx+1}. {title}", callback_data=f"dl_{vid_id}")])
        await message.answer(f"Qidiruv natijalari ({query}). Yuklab olish uchun tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    except Exception:
        await message.answer("Qidiruvda xatolik yuz berdi, qayta urinib ko'ring.")
    finally:
        await wait_msg.delete()

@dp.callback_query(F.data.startswith("dl_"))
async def download_selected_music(call: types.CallbackQuery):
    vid_id = call.data.split("dl_")[1]
    title = search_cache.get(vid_id, "Musiqa")
    await call.answer("Musiqa yuklanmoqda...")
    wait_msg = await call.message.answer("Original MP3 fayl tayyorlanmoqda, kuting...")
    uid = call.from_user.id
    out_tmpl = f"track_{uid}.%(ext)s"
    mp3_file = f"track_{uid}.mp3"
    try:
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": out_tmpl,
            "quiet": True,
            "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
        }
        url = f"https://youtube.com{vid_id}"
        await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(ydl_opts).download([url]))
        if os.path.exists(mp3_file):
            await call.message.answer_audio(FSInputFile(mp3_file), title=title, caption="Raqamli Kapital media xizmati.")
        else:
            await call.message.answer("Faylni yuklab bo'lmadi.")
    except Exception:
        await call.message.answer("Yuklashda xatolik yuz berdi.")
    finally:
        await wait_msg.delete()
        if os.path.exists(mp3_file): os.remove(mp3_file)

@dp.callback_query(F.data.startswith("fullsong_"))
async def find_full_song_from_video(call: types.CallbackQuery):
    query = call.data.split("fullsong_")[1]
    await call.answer("To'liq versiya qidirilmoqda...")
    await search_music_list(call.message, query)

@dp.message(F.text.startswith("http"))
async def handle_link(message: types.Message):
    users_db.add(message.from_user.id)
    if not await is_subscribed(message.from_user.id):
        await message.answer("Davom etish uchun avval kanalga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    wait_msg = await message.answer("Media fayl yuklanmoqda, kuting...")
    uid = message.from_user.id
    v_file = f"vid_{uid}.mp4"
    a_file = f"aud_{uid}.mp3"
    try:
        ydl_opts = {"format": "best[ext=mp4]/best", "outtmpl": v_file, "quiet": True, "max_filesize": 45000000}
        info = await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(message.text.strip(), download=True))
        track_name = (info.get("track") or info.get("title") or "music")[:35]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="To'liq original musiqani topish", callback_data=f"fullsong_{track_name}")]
        ])
        if os.path.exists(v_file):
            await message.answer_video(FSInputFile(v_file), caption="Raqamli Kapital media xizmati.", reply_markup=kb)
            os.system(f"ffmpeg -i {v_file} -vn -ab 192k -ar 44100 -y {a_file} -loglevel quiet")
            if os.path.exists(a_file):
                await message.answer_audio(FSInputFile(a_file), title=track_name, caption="Videoning audiotreki")
    except Exception:
        await message.answer("Ushbu havoladan faylni yuklab bo'lmadi. Havola ochiq ekanini tekshiring.")
    finally:
        await wait_msg.delete()
        for f in [v_file, a_file]:
            if os.path.exists(f): os.remove(f)

@dp.message(F.photo)
async def handle_photo(message: types.Message):
    if not await is_subscribed(message.from_user.id):
        await message.answer("Davom etish uchun avval kanalga obuna bo'ling.", reply_markup=sub_keyboard())
        return
    wait_msg = await message.answer("Rasm tahlil qilinmoqda...")
    p_path = f"img_{message.from_user.id}.jpg"
    try:
        photo = message.photo[-1]
        file = await bot.get_file(photo.file_id)
        await bot.download_file(file.file_path, p_path)
        uploaded = await asyncio.to_thread(ai_client.files.upload, file=p_path)
        prompt = message.caption or "Ushbu rasmni batafsil tahlil qil va o'zbek tilida jiddiy, aniq hamda emodzilarsiz javob ber."
        resp = await asyncio.to_thread(
            ai_client.models.generate_content,
            model="gemini-2.5-flash",
        
