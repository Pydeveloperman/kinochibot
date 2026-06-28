"""
⭐ PAYMENT HANDLERS — Telegram Stars orqali pulli kino sotib olish.
"""
from telegram import Update
from telegram.ext import ContextTypes

from config import log
from database import (
    is_banned, get_movie_full, has_purchased, record_purchase, get_forward_protect,
)
from utils import esc, bot_username


async def on_buy_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """buy|CODE callback — Telegram Stars invoice yuborish."""
    q = update.callback_query
    await q.answer()
    u = q.from_user

    if is_banned(u.id):
        await q.answer("⛔ Siz botdan foydalana olmaysiz.", show_alert=True)
        return

    _, code = q.data.split("|", 1)
    movie = get_movie_full(code)
    if not movie:
        await q.answer("❌ Kino topilmadi.", show_alert=True)
        return

    if has_purchased(u.id, code):
        await q.answer("✅ Siz bu kinoni allaqachon sotib olgansiz!", show_alert=True)
        return

    # Telegram Stars invoice
    await context.bot.send_invoice(
        chat_id=u.id,
        title=movie["title"],
        description=f"🎬 {movie['title']} kinosi uchun to'lov",
        payload=f"movie_{code}",          # to'lovni aniqlaymiz
        currency="XTR",                   # Telegram Stars
        prices=[{"label": movie["title"], "amount": movie["price"]}],
        provider_token="",                # Stars uchun bo'sh qoladi
    )
    await q.answer()


async def on_pre_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stars to'lovini tasdiqlash."""
    query = update.pre_checkout_query
    payload = query.invoice_payload
    if payload.startswith("movie_"):
        code = payload[6:]
        movie = get_movie_full(code)
        if movie and movie["is_paid"]:
            await query.answer(ok=True)
            return
    await query.answer(ok=False, error_message="❌ To'lov ma'lumotlari noto'g'ri.")


async def on_successful_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Muvaffaqiyatli to'lovdan keyin kinoni yuborish."""
    u = update.effective_user
    payment = update.message.successful_payment
    payload = payment.invoice_payload
    stars = payment.total_amount

    if not payload.startswith("movie_"):
        return
    code = payload[6:]
    movie = get_movie_full(code)
    if not movie:
        await update.message.reply_text("❌ Kino topilmadi. Admin bilan bog'laning.")
        return

    record_purchase(u.id, code, stars)
    uname = await bot_username(context)
    caption = (
        f"🎬 <b>{esc(movie['title'])}</b>\n"
        f"{'─' * 28}\n"
        f"✅ Kino muvaffaqiyatli yuklandi!\n"
        f"💫 To'lov: {stars} ⭐ Stars\n\n"
        f"🤖 Bot: @{uname}"
    )
    await context.bot.send_video(
        chat_id=u.id,
        video=movie["file_id"],
        caption=caption,
        parse_mode="HTML",
        protect_content=get_forward_protect()
    )
    log.info("Purchase: user=%s code=%s stars=%s", u.id, code, stars)
