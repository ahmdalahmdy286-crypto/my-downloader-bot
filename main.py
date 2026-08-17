import os
import asyncio
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes
import yt_dlp

# جلب توكن البوت من متغيرات البيئة في Koyeb
TOKEN = os.getenv("BOT_TOKEN")

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# طابور معالجة الطلبات
download_queue = asyncio.Queue()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        "أهلاً بك عزيزي! 🤖\n\n"
        "- البوت مخصص لتحميل الفيديوهات من منصات متعددة (X/تويتر، يوتيوب، تيك توك، انستغرام...).\n"
        "أرسل رابط الفيديو للبدء."
    )
    await update.message.reply_text(welcome_text)

async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text.strip()
    if not url.startswith("http"):
        return

    msg = await update.message.reply_text("⏳ جارٍ جلب محتوى الرابط، يرجى الانتظار...")

    ydl_opts = {'quiet': True, 'no_warnings': True}
    try:
        loop = asyncio.get_running_loop()
        info = await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(url, download=False))
        formats = info.get('formats', [])

        keyboard = []
        seen_heights = set()

        for f in formats:
            height = f.get('height')
            if f.get('vcodec') != 'none' and height and height not in seen_heights:
                seen_heights.add(height)
                keyboard.append([InlineKeyboardButton(f"🎬 الجودة ({height}p)", callback_data=f"{height}|{url}")])

        if not keyboard:
            keyboard.append([InlineKeyboardButton("🎬 أفضل جودة متاحة", callback_data=f"best|{url}")])

        reply_markup = InlineKeyboardMarkup(keyboard)
        await msg.edit_text("اختر جودة الفيديو المطلوبة:", reply_markup=reply_markup)

    except Exception as e:
        logging.error(f"Error fetching formats: {e}")
        await msg.edit_text("❌ حدث خطأ غير متوقع أثناء معالجة طلبك.")

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data.split("|")
    quality = data[0]
    url = data[1]

    queue_pos = download_queue.qsize() + 1
    await query.edit_message_text(
        f"⏳ تم استلام طلبك بنجاح!\n\n"
        f"📋 أنت الآن رقم {queue_pos} في قائمة الانتظار.\n"
        f"⏰ سيتم إعلامك فور اكتمال التحميل."
    )

    await download_queue.put((query, quality, url))

async def queue_worker(app):
    while True:
        query, quality, url = await download_queue.get()
        try:
            status_msg = await query.message.reply_text("📥 جارٍ تحميل الفيديو وإرساله...")
            
            format_spec = f'bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best' if quality != 'best' else 'best'
            filename_template = f"video_{query.from_user.id}.%(ext)s"

            ydl_opts = {
                'format': format_spec,
                'outtmpl': filename_template,
                'quiet': True,
                'max_filesize': 50 * 1024 * 1024
            }

            loop = asyncio.get_running_loop()
            info = await loop.run_in_executor(None, lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(url, download=True))
            filename = yt_dlp.YoutubeDL(ydl_opts).prepare_filename(info)

            with open(filename, 'rb') as video_file:
                await query.message.reply_video(video=video_file, caption="تم التحميل بنجاح ✨")

            await status_msg.delete()

            if os.path.exists(filename):
                os.remove(filename)

        except Exception as e:
            logging.error(f"Error downloading: {e}")
            await query.message.reply_text("❌ حدث خطأ أثناء تحميل الفيديو.")
        finally:
            download_queue.task_done()

async def post_init(application):
    asyncio.create_task(queue_worker(application))

if __name__ == '__main__':
    app = ApplicationBuilder().token(TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))
    app.add_handler(CallbackQueryHandler(button_callback))

    print("Bot starting...")
    app.run_polling()
