"""
🎬 Kino Bot — bo'laklarga bo'lingan versiya (v4)

Fayl tuzilishi:
    config.py           — token, adminlar, sozlamalar
    database.py          — SQLite bilan ishlash (yagona joy)
    utils.py              — umumiy yordamchilar (esc, check_sub, admin_state)
    user_handlers.py      — foydalanuvchi: /start, referal, hisobim, kino kodi
    admin_handlers.py     — admin panel + pul qo'shish/ayirish + broadcast va h.k.
    payment_handlers.py   — Telegram Stars to'lovlari
    main.py               — shu fayl: handlerlarni ro'yxatdan o'tkazadi va ishga tushiradi

Ishga tushirish: python main.py
"""
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    PreCheckoutQueryHandler,
    filters,
)

from config import BOT_TOKEN, log
from database import init_db
from user_handlers import cmd_start, on_check_sub, on_text, on_user_cb, cmd_ref, cmd_promo
from admin_handlers import (
    cmd_admin, cmd_cancel, cmd_delchannel, on_admin_cb,
    handle_admin_input, handle_admin_media,
)
from payment_handlers import on_buy_cb, on_pre_checkout, on_successful_payment


def main():
    init_db()

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .concurrent_updates(True)
        .build()
    )

    # ── Foydalanuvchi ──
    app.add_handler(CommandHandler("start",      cmd_start))
    app.add_handler(CommandHandler("ref",        cmd_ref))
    app.add_handler(CommandHandler("promo",      cmd_promo))
    app.add_handler(CallbackQueryHandler(on_check_sub, pattern="^check_sub$"))
    app.add_handler(CallbackQueryHandler(on_buy_cb,    pattern=r"^buy\|"))
    app.add_handler(CallbackQueryHandler(
        on_user_cb, pattern=r"^(my_refs|hisobim|back_home|pay_balance\|.+)$"
    ))

    # ── Admin ──
    app.add_handler(CommandHandler("admin",      cmd_admin))
    app.add_handler(CommandHandler("cancel",     cmd_cancel))
    app.add_handler(CommandHandler("delchannel", cmd_delchannel))
    app.add_handler(CallbackQueryHandler(on_admin_cb, pattern=r"^adm\|"))

    # ── To'lov handlerlari (Telegram Stars) ──
    app.add_handler(PreCheckoutQueryHandler(on_pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, on_successful_payment))

    # ── Broadcast uchun barcha media turlari ──
    any_media = (
        filters.PHOTO | filters.AUDIO | filters.Document.ALL |
        filters.Sticker.ALL | filters.VOICE | filters.VIDEO_NOTE |
        filters.ANIMATION
    )
    app.add_handler(MessageHandler(any_media & ~filters.COMMAND, handle_admin_media))

    # ── Video: kino qo'shish + broadcast ──
    app.add_handler(MessageHandler(filters.VIDEO & ~filters.COMMAND, handle_admin_input))

    # ── Matn: user kodi yoki admin input ──
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    log.info("🎬 Kino bot ishga tushdi")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
