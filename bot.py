import os
import asyncio
import subprocess
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

TOKEN = "8530078203:AAG4WtRq-0Ssd71Vb3aZVsHHxTzC2XreqSw"  # ¡Cambia esto!

bot = Bot(token=TOKEN, parse_mode="HTML")
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

class CompressionState(StatesGroup):
    waiting_for_quality = State()

def get_resolution_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📺 720p (Mejor calidad ~50-70% tamaño original)", callback_data="res_720")],
        [InlineKeyboardButton(text="📺 480p (Equilibrio perfecto ~30-50% tamaño)", callback_data="res_480")],
        [InlineKeyboardButton(text="📺 360p (Máxima compresión ~15-30% tamaño)", callback_data="res_360")],
        [InlineKeyboardButton(text="❌ Cancelar", callback_data="cancel")]
    ])
    return keyboard

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.reply(
        "¡Hola! 👋\n"
        "Reenvíame cualquier video (hasta 4 GB).\n"
        "Lo comprimiré a <b>30 FPS progresivo</b> y tú eliges la resolución final:\n"
        "720p, 480p o 360p.\n"
        "¡Ahorra gigas sin descargar nada en tu móvil! 🚀"
    )

@dp.message(types.ContentType.VIDEO)
async def handle_video(message: types.Message, state: FSMContext):
    video = message.video
    original_size_mb = round(video.file_size / 1024 / 1024, 1)
    original_res = f"{video.width}x{video.height}"

    await message.reply(
        f"📥 Video recibido: <b>{original_size_mb} MB</b>\n"
        f"Resolución original: <b>{original_res}</b>\n\n"
        "Elige la resolución final:\n"
        "Todas las versiones tendrán:\n"
        "• <b>30 FPS</b>\n"
        "• <b>Progresivo (p)</b>\n"
        "• Códec H.264 optimizado",
        reply_markup=get_resolution_keyboard()
    )

    await state.update_data(file_id=video.file_id, original_size=original_size_mb, original_res=original_res)
    await state.set_state(CompressionState.waiting_for_quality)

@dp.callback_query(lambda c: c.data in ["res_720", "res_480", "res_360", "cancel"])
async def process_resolution(callback: types.CallbackQuery, state: FSMContext):
    if callback.data == "cancel":
        await callback.message.edit_text("❌ Compresión cancelada.")
        await state.clear()
        return

    res_map = {
        "res_720": ("720p", "1280:720", 23, "medium"),
        "res_480": ("480p", "854:480", 26, "fast"),
        "res_360": ("360p", "640:360", 28, "veryfast")
    }
    label, scale, crf, preset = res_map[callback.data]

    data = await state.get_data()
    original_size = data["original_size"]
    original_res = data["original_res"]

    await callback.message.edit_text(
        f"🎯 Compresión a <b>{label}</b> seleccionada\n"
        f"🔄 Iniciando... (30 FPS progresivo)\n\n"
        f"<i>Progreso: 0%</i>"
    )

    file = await bot.get_file(data["file_id"])
    original_path = "original.mp4"
    compressed_path = f"comprimido_{label}.mp4"
    await bot.download_file(file.file_path, original_path)

    cmd = [
        'ffmpeg', '-y', '-i', original_path,
        '-c:v', 'libx264',
        '-preset', preset,
        '-crf', str(crf),
        '-vf', f"scale={scale}:flags=lanczos,fps=30",  # Escala + 30 FPS
        '-c:a', 'aac', '-b:a', '128k',
        '-movflags', '+faststart',
        '-pix_fmt', 'yuv420p',
        compressed_path
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )

    progress_message = await callback.message.reply("⏳ Procesando: 0%")

    total_duration = float((await (await asyncio.create_subprocess_exec(
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', original_path,
        stdout=asyncio.subprocess.PIPE
    )).communicate())[0].decode().strip())

    while True:
        line = await process.stderr.readline()
        if not line:
            break
        line = line.decode().strip()
        if "time=" in line:
            try:
                time_str = line.split("time=")[1].split()[0]
                h, m, s = map(float, time_str.split(":"))
                current = h*3600 + m*60 + s
                progress = min(100, int(current / total_duration * 100))
                bar = "█" * (progress // 5) + "░" * (20 - progress // 5)
                await progress_message.edit_text(f"🔄 Comprimiendo a <b>{label}</b>\n\n{bar} {progress}%")
            except:
                pass

    await process.wait()

    final_size_mb = round(os.path.getsize(compressed_path) / 1024 / 1024, 1)
    reduction = round((1 - final_size_mb / original_size) * 100, 1)

    await progress_message.delete()
    await callback.message.reply(
        f"✅ ¡Listo!\n"
        f"📊 Original: <b>{original_size} MB</b> ({original_res})\n"
        f"→ Final: <b>{final_size_mb} MB</b> ({label})\n"
        f"💾 Reducción: <b>{reduction}%</b>\n"
        f"⚙️ 30 FPS • Progresivo"
    )

    with open(compressed_path, 'rb') as f:
        await bot.send_video(
            callback.message.chat.id,
            f,
            caption=f"Video comprimido a {label} ({final_size_mb} MB)\n30 FPS progresivo",
            supports_streaming=True
        )

    for p in [original_path, compressed_path]:
        if os.path.exists(p):
            os.remove(p)

    await state.clear()

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())