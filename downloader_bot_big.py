import asyncio
import os
import shutil
import tempfile
from pathlib import Path

import yt_dlp
from telethon import Button, TelegramClient, events

API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
BOT_TOKEN = os.environ["BOT_TOKEN"]
MAX_SIZE = 2000 * 1024 * 1024  # около 2 ГБ

links = {}
queue = asyncio.Semaphore(2)  # не больше двух загрузок сразу


def download(url: str, kind: str, folder: str) -> Path:
    if kind == "audio":
        fmt = "bestaudio[ext=m4a]/bestaudio"
    elif shutil.which("ffmpeg"):
        fmt = "bv*[ext=mp4][height<=1080]+ba[ext=m4a]/b[ext=mp4]/b"
    else:
        fmt = "b[ext=mp4]/b"

    options = {
        "format": fmt,
        "outtmpl": f"{folder}/%(title).80s.%(ext)s",
        "noplaylist": True,
        "max_filesize": MAX_SIZE,
        "quiet": True,
    }
    
    cookies = os.getenv("YT_COOKIES")
    if cookies:
        cookie_file = Path(folder) / "cookies.txt"
        cookie_file.write_text(cookies, encoding="utf-8")
        options["cookiefile"] = str(cookie_file)
        
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)

    items = info.get("requested_downloads") or []
    path = Path(items[0]["filepath"]) if items else None
    if not path or not path.exists() or path.stat().st_size > MAX_SIZE:
        raise ValueError("Файл слишком большой или не скачался")
    return path


async def main():
    client = TelegramClient("bot", API_ID, API_HASH)
    await client.start(bot_token=BOT_TOKEN)

    @client.on(events.NewMessage(incoming=True))
    async def get_link(event):
        url = event.raw_text.strip()
        if url.startswith("/start"):
            await event.reply("Пришлите ссылку на видео или музыку.")
        elif url.startswith(("http://", "https://")):
            message = await event.reply(
                "Что скачать?",
                buttons=[Button.inline("🎬 Видео", b"video"),
                         Button.inline("🎵 Музыка", b"audio")],
            )
            links[(event.chat_id, message.id)] = url
        else:
            await event.reply("Это не похоже на ссылку.")

    @client.on(events.CallbackQuery)
    async def send_file(event):
        await event.answer()
        url = links.pop((event.chat_id, event.message_id), None)
        if not url:
            await event.edit("Пришлите ссылку ещё раз.")
            return

        await event.edit("⏳ Скачиваю... Большие файлы идут долго.")
        with tempfile.TemporaryDirectory() as folder:
            try:
                async with queue:
                    path = await asyncio.to_thread(download, url, event.data.decode(), folder)
                await event.edit("📤 Отправляю...")
                await client.send_file(event.chat_id, path, supports_streaming=True)
                await event.edit("✅ Готово")
            except Exception as error:
                print(error)
                await event.edit("❌ Не получилось. Подробности в окне PowerShell.")

    print("Бот запущен")
    await client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
