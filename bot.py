import os, asyncio, logging, aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command, CommandObject
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
import yt_dlp
from google import genai
from google.genai import types as gtypes

BOT_TOKEN = os.getenv("BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_KEY")
CHANNEL_ID = os.getenv("CHANNEL_ID", "@ma_xalla")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
ai_client = genai.Client(api_key=GEMINI_KEY)

user_mode, users_db, referrals, search_cache = {}, set(), {}, {}
admin_id = None

main_menu = ReplyKeyboardMarkup(keyboard=[
    [KeyboardButton(text="Video yuklash"), KeyboardButton(text="Musiqa qidirish")],
    [KeyboardButton(text="AI yordamchi"), KeyboardButton(text="Shaxsiy kabinet")],
    [KeyboardButton(text="Do'stlarni taklif qilish")]
], resize_keyboard=True)

async def is_subscribed(uid: int) -> bool:
    try:
        m = await bot.get_chat_member(CHANNEL_ID, uid)
        return m.status in ["member", "administrator", "creator"]
    except Exception:
        return True

def sub_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Kanalga obuna bo'lish", url=f"https://t.me{CHANNEL_ID.lstrip('@')}")],
        [InlineKeyboardButton(text="Obunani tekshirish", callback_data="check_sub")]
    ])

@dp.message(CommandStart())
async def start_cmd(msg: types.Message, command: CommandObject):
    global admin_id
    uid = msg.from_user.id
    if uid not in users_db and command.args and command.args.isdigit():
        ref = int(command.args)
        if ref != uid: referrals[ref] = referrals.get(ref, 0) + 1
    users_db.add(uid)
    if admin_id is None: admin_id = uid
    user_mode[uid] = "ai"
    if not await is_subscribed(uid):
        await msg.answer("Xizmatdan foydalanish uchun avval Raqamli Kapital kanaliga obuna bo'ling.", reply_markup=sub_kb())
        return
    await msg.answer("Raqamli Kapital tizimiga xush kelibsiz. Video havolasini yuboring, musiqa nomini yozing yoki AI yordamchidan foydalaning.", reply_markup=main_menu)

@dp.message(Command("admin"))
async def admin_cmd(msg: types.Message):
    if msg.from_user.id == admin_id:
        user_mode[msg.from_user.id] = "broadcast"
        await msg.answer(f"Foydalanuvchilar soni: {len(users_db)}. Barchaga xabar yuborish uchun matn yozing:")

@dp.callback_query(F.data == "check_sub")
async def check_sub_cb(call: types.CallbackQuery):
    if await is_subscribed(call.from_user.id):
        await call.message.delete()
        await call.message.answer("Obuna tasdiqlandi. Barcha xizmatlar ochildi.", reply_markup=main_menu)
    else:
        await call.answer("Siz hali kanalga obuna bo'lmadingiz.", show_alert=True)

@dp.message(F.text == "Video yuklash")
async def btn_video(msg: types.Message):
    user_mode[msg.from_user.id] = "video"
    await msg.answer("Instagram, TikTok, YouTube yoki Pinterest havolasini yuboring.")

@dp.message(F.text == "Musiqa qidirish")
async def btn_music(msg: types.Message):
    user_mode[msg.from_user.id] = "music"
    await msg.answer("Istalgan qo'shiq yoki ijrochi nomini yozing (jahon, turk, arab, o'zbek musiqalari).")

@dp.message(F.text == "AI yordamchi")
async def btn_ai(msg: types.Message):
    user_mode[msg.from_user.id] = "ai"
    await msg.answer("Savolingizni yozing, rasm yoki ovozli xabar yuboring.")

@dp.message(F.text == "Shaxsiy kabinet")
async def btn_prof(msg: types.Message):
    uid = msg.from_user.id
    await msg.answer(f"ID: {uid}\nTaklif qilingan do'stlar: {referrals.get(uid, 0)} nafar\nTarif: Cheksiz bepul")

@dp.message(F.text == "Do'stlarni taklif qilish")
async def btn_ref(msg: types.Message):
    me = await bot.get_me()
    await msg.answer(f"Shaxsiy taklif havolangiz:\nhttps://t.me{me.username}?start={msg.from_user.id}")

async def search_music(msg: types.Message, query: str):
    w = await msg.answer("Musiqa qidirilmoqda...")
    try:
        opts = {"quiet": True, "extract_flat": True, "default_search": "ytsearch5"}
        info = await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(opts).extract_info(query, download=False))
        entries = info.get("entries", [])[:5]
        if not entries:
            await msg.answer("Hech narsa topilmadi.")
            return
        btns = []
        for i, item in enumerate(entries):
            vid = item.get("id")
            title = (item.get("title") or "Musiqa")[:40]
            search_cache[vid] = title
            btns.append([InlineKeyboardButton(text=f"{i+1}. {title}", callback_data=f"dl_{vid}")])
        await msg.answer("Yuklab olish uchun tanlang:", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    except Exception:
        await msg.answer("Qidiruvda xatolik yuz berdi.")
    finally:
        await w.delete()

@dp.callback_query(F.data.startswith("dl_"))
async def dl_music(call: types.CallbackQuery):
    vid = call.data.split("dl_")[1]
    title = search_cache.get(vid, "Musiqa")
    await call.answer("Yuklanmoqda...")
    w = await call.message.answer("Original MP3 tayyorlanmoqda...")
    mp3 = f"t_{call.from_user.id}.mp3"
    try:
        opts = {"format": "bestaudio/best", "outtmpl": f"t_{call.from_user.id}.%(ext)s", "quiet": True,
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}]}
        await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(opts).download([f"https://youtube.com{vid}"]))
        if os.path.exists(mp3):
            await call.message.answer_audio(FSInputFile(mp3), title=title)
    except Exception:
        await call.message.answer("Yuklab bo'lmadi.")
    finally:
        await w.delete()
        if os.path.exists(mp3): os.remove(mp3)

@dp.callback_query(F.data.startswith("fs_"))
async def full_song(call: types.CallbackQuery):
    await call.answer("Qidirilmoqda...")
    await search_music(call.message, call.data.split("fs_")[1])

async def fallback_download(url: str, vpath: str) -> bool:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post("https://cobalt.tools", json={"url": url}, headers={"Accept": "application/json", "Content-Type": "application/json"}, timeout=20) as r:
                data = await r.json()
                dl_url = data.get("url")
                if dl_url:
                    async with s.get(dl_url, timeout=30) as vr:
                        with open(vpath, "wb") as f:
                            f.write(await vr.read())
                    return os.path.exists(vpath) and os.path.getsize(vpath) > 1000
    except Exception:
        pass
    return False

@dp.message(F.text.startswith("http"))
async def handle_url(msg: types.Message):
    if not await is_subscribed(msg.from_user.id):
        await msg.answer("Avval kanalga obuna bo'ling.", reply_markup=sub_kb())
        return
    w = await msg.answer("Media yuklanmoqda...")
    uid = msg.from_user.id
    vf, af = f"v_{uid}.mp4", f"a_{uid}.mp3"
    url = msg.text.strip()
    tname = "music"
    try:
        try:
            opts = {"format": "best[ext=mp4]/best", "outtmpl": vf, "quiet": True, "max_filesize": 45000000}
            info = await asyncio.to_thread(lambda: yt_dlp.YoutubeDL(opts).extract_info(url, download=True))
            tname = (info.get("track") or info.get("title") or "music")[:30]
        except Exception:
            await fallback_download(url, vf)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="To'liq original musiqani topish", callback_data=f"fs_{tname}")]])
        if os.path.exists(vf):
            await msg.answer_video(FSInputFile(vf), caption="Raqamli Kapital media xizmati.", reply_markup=kb)
            os.system(f"ffmpeg -i {vf} -vn -ab 192k -ar 44100 -y {af} -loglevel quiet")
            if os.path.exists(af): await msg.answer_audio(FSInputFile(af), title=tname)
        else:
            await msg.answer("Ushbu havoladan yuklab bo'lmadi. Profil yopiq emasligini tekshiring.")
    except Exception:
        await msg.answer("Havoladan yuklab bo'lmadi.")
    finally:
        await w.delete()
        for f in [vf, af]:
            if os.path.exists(f): os.remove(f)

@dp.message(F.photo)
async def handle_img(msg: types.Message):
    if not await is_subscribed(msg.from_user.id): return
    w = await msg.answer("Rasm tahlil qilinmoqda...")
    pp = f"i_{msg.from_user.id}.jpg"
    try:
        f = await bot.get_file(msg.photo[-1].file_id)
        await bot.download_file(f.file_path, pp)
        with open(pp, "rb") as img_f:
            img_bytes = img_f.read()
        prompt = msg.caption or "Rasmni o'zbek tilida jiddiy, aniq va emodzilarsiz tahlil qil."
        res = await asyncio.to_thread(
            ai_client.models.generate_content,
            model="gemini-2.5-flash",
            contents=[prompt, gtypes.Part.from_bytes(data=img_bytes, mime_type="image/jpeg")]
        )
        await msg.answer(res.text)
    except Exception:
        await msg.answer("Rasmni tahlil qilib bo'lmadi.")
    finally:
        await w.delete()
        if os.path.exists(pp): os.remove(pp)

@dp.message(F.voice)
async def handle_voice(msg: types.Message):
    if not await is_subscribed(msg.from_user.id): return
    w = await msg.answer("Ovoz tahlil qilinmoqda...")
    vp = f"o_{msg.from_user.id}.ogg"
    try:
        f = await bot.get_file(msg.voice.file_id)
        await bot.download_file(f.file_path, vp)
        with open(vp, "rb") as aud_f:
            aud_bytes = aud_f.read()
        res = await asyncio.to_thread(
            ai_client.models.generate_content,
            model="gemini-2.5-flash",
            contents=["Ovozli xabarga o'zbek tilida jiddiy, aniq va emodzilarsiz javob ber.", gtypes.Part.from_bytes(data=aud_bytes, mime_type="audio/ogg")]
        )
        await msg.answer(res.text)
    except Exception:
        await msg.answer("Ovozli xabarni qayta ishlab bo'lmadi.")
    finally:
        await w.delete()
        if os.path.exists(vp): os.remove(vp)

@dp.message(F.text)
async def handle_txt(msg: types.Message):
    uid = msg.from_user.id
    users_db.add(uid)
    if uid == admin_id and user_mode.get(uid) == "broadcast":
        user_mode[uid] = "ai"
        for u in list(users_db):
            try: await bot.send_message(u, msg.text)
            except Exception: pass
        await msg.answer("Xabar yuborildi.")
        return
    if not await is_subscribed(uid):
        await msg.answer("Avval kanalga obuna bo'ling.", reply_markup=sub_kb())
        return
    if user_mode.get(uid) == "music":
        await search_music(msg, msg.text.strip())
        return
    w = await msg.answer("So'rov qayta ishlanmoqda...")
    try:
        res = await asyncio.to_thread(ai_client.models.generate_content, model="gemini-2.5-flash", contents=f"O'zbek tilida jiddiy, aniq va emodzilarsiz javob ber: {msg.text}")
        await msg.answer(res.text)
    except Exception:
        await msg.answer("Javob berishda xatolik yuz berdi.")
    finally:
        await w.delete()

async def web_srv():
    app = web.Application()
    app.router.add_get("/", lambda r: web.Response(text="OK"))
    r = web.AppRunner(app)
    await r.setup()
    await web.TCPSite(r, "0.0.0.0", int(os.environ.get("PORT", 10000))).start()

async def main():
    logging.basicConfig(level=logging.INFO)
    await web_srv()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
    
