"""
👤 USER HANDLERS — oddiy foydalanuvchilar bilan bog'liq barcha handlerlar.

Tuzilma:
- /start, kino kodi, promokod, obuna tekshiruvi   -> on_text / cmd_start
- "🔗 Referal tizimi" tugmasi                      -> on_user_cb (my_refs)
- "💳 Hisobim" tugmasi (balans + referal qisqacha) -> on_user_cb (hisobim)
- Pulli kino sotib olish (Stars / balansdan)       -> _send_movie_to_user, on_user_cb
"""
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from database import (
    upsert_user, is_banned, is_admin, get_user_info, get_user_ref_stats,
    get_user_balance, get_ref_reward, get_movie_full, has_purchased,
    deduct_balance, record_purchase, get_promo, has_used_promo, use_promo,
    add_balance,
)
from utils import esc, bot_username, check_sub, send_sub_prompt, admin_state
from config import log


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    args = context.args  # /start <arg>

    # Referal yoki kino deep link aniqlash
    ref_id = None
    movie_code = None
    if args:
        arg = args[0]
        if arg.startswith("ref_") and arg[4:].lstrip("-").isdigit():
            ref_id = int(arg[4:])
            if ref_id == u.id:
                ref_id = None  # o'ziga referalni hisoblashdan saqlaymiz
        elif len(arg) == 6 and arg.isalnum():
            movie_code = arg.upper()

    is_new = upsert_user(u.id, u.username, u.full_name, referred_by=ref_id)

    # Yangi foydalanuvchi referral orqali kelgan bo'lsa — referga xabar
    if is_new and ref_id:
        reward = get_ref_reward()
        try:
            ref_user = get_user_info(ref_id)
            if ref_user:
                ref_stats = get_user_ref_stats(ref_id)
                count = ref_stats["ref_count"] if ref_stats else "?"
                new_balance = get_user_balance(ref_id)
                await context.bot.send_message(
                    chat_id=ref_id,
                    text=(
                        f"🎉 <b>Yangi referal!</b>\n\n"
                        f"👤 {esc(u.full_name or u.first_name)} sizning havolangiz orqali keldi.\n"
                        f"💰 Hisobingizga <b>{reward:,} UZS</b> qo'shildi!\n"
                        f"📊 Jami referallar: <b>{count}</b> ta\n"
                        f"💳 Joriy balans: <b>{new_balance:,} UZS</b>"
                    ),
                    parse_mode="HTML"
                )
        except Exception:
            pass

    # Ban tekshiruvi
    if is_banned(u.id):
        await update.message.reply_text("⛔ Siz botdan foydalana olmaysiz.")
        return

    missing = await check_sub(u.id, context)
    if missing:
        if movie_code:
            context.user_data["pending_code"] = movie_code
        await send_sub_prompt(update.message, missing)
        return

    # Deep link — kino kodi bilan kelgan
    if movie_code:
        await _send_movie_to_user(update.message, u, movie_code, context)
        return

    await update.message.reply_text(
        home_text(u),
        parse_mode="HTML",
        reply_markup=home_kb()
    )


def home_text(u) -> str:
    """Asosiy /start xabari. Balans/referal raqamlari endi bu yerda emas —
    ular '🔗 Referal tizimi' -> '💳 Hisobim' tugmalari orqali ko'rsatiladi."""
    return (
        f"🎬 <b>Kino Botga Xush Kelibsiz, {esc(u.first_name)}!</b>\n\n"
        f"Kino olish uchun 6 ta belgidan iborat kodni yuboring.\n"
        f"Masalan: <code>AB12CD</code>\n\n"
        f"🎟 Promokod bo'lsa — matn sifatida yuboring!"
    )


def home_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔗 Referal tizimi", callback_data="my_refs")],
    ])


def referral_text(ref_link: str, ref_count: int, reward: int) -> str:
    return (
        f"🔗 <b>Referal tizimi</b>\n"
        f"{'─' * 30}\n"
        f"👥 Jami taklif qilganlar: <b>{ref_count}</b> ta\n"
        f"💰 Har referal uchun: <b>{reward:,} UZS</b>\n"
        f"{'─' * 30}\n"
        f"🔗 Havolangiz:\n<code>{ref_link}</code>\n\n"
        f"Havolani do'stlaringizga yuboring — ular bot orqali ro'yxatdan o'tganda "
        f"hisobingizga <b>{reward:,} UZS</b> tushadi!\n\n"
        f"💳 Joriy balansingizni ko'rish uchun pastdagi <b>Hisobim</b> tugmasini bosing."
    )


def referral_kb(ref_link: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Hisobim", callback_data="hisobim")],
        [InlineKeyboardButton("📤 Do'stlarga yuborish", switch_inline_query=ref_link)],
        [InlineKeyboardButton("🔙 Bosh sahifa", callback_data="back_home")],
    ])


def hisobim_text(balance: int, ref_count: int, reward: int) -> str:
    return (
        f"💳 <b>Hisobim</b>\n"
        f"{'─' * 30}\n"
        f"💰 Balansingiz: <b>{balance:,} UZS</b>\n"
        f"👥 Referallar: <b>{ref_count}</b> ta\n"
        f"🎁 Har referal uchun: <b>{reward:,} UZS</b>\n"
        f"{'─' * 30}\n"
        f"💡 <i>Yig'ilgan pulni pulli kinolarni sotib olishda ishlatasiz.</i>"
    )


def hisobim_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔙 Referal tizimi", callback_data="my_refs")],
        [InlineKeyboardButton("🏠 Bosh sahifa", callback_data="back_home")],
    ])


async def on_check_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if is_banned(q.from_user.id):
        await q.edit_message_text("⛔ Siz botdan foydalana olmaysiz.")
        return

    missing = await check_sub(q.from_user.id, context)
    if missing:
        kb = [[InlineKeyboardButton(f"📢 {n}", url=l)] for n, l in missing]
        kb.append([InlineKeyboardButton("✅ Obuna bo'ldim", callback_data="check_sub")])
        lines = "\n".join(f"• {n}" for n, _ in missing)
        await q.edit_message_text(
            f"❌ Hali obuna bo'lmadingiz:\n\n{lines}",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup(kb)
        )
    else:
        # Obunadan keyin pending kino kodi bo'lsa yuboramiz
        pending = context.user_data.pop("pending_code", None)
        if pending:
            await q.edit_message_text("✅ <b>Rahmat!</b> Kino yuklanmoqda...", parse_mode="HTML")
            await _send_movie_to_user(q.message, q.from_user, pending, context)
        else:
            await q.edit_message_text(
                "✅ <b>Rahmat!</b> Endi kino kodini yuboring:",
                parse_mode="HTML"
            )


async def _send_movie_to_user(message, user, code, context):
    """Kinoni foydalanuvchiga yuborish — pulli/bepul tekshiruvi bilan."""
    movie = get_movie_full(code)
    if not movie:
        await message.reply_text("❌ Kod topilmadi. To'g'ri kodni kiriting.")
        return

    uname = await bot_username(context)
    # Ko'rishlar soni oshirish
    from database import db
    with db() as conn:
        conn.execute("UPDATE movies SET views=views+1 WHERE code=?", (code,))

    if movie["is_paid"] and not is_admin(user.id):
        # Sotib olinganmi?
        if has_purchased(user.id, code):
            caption = (
                f"🎬 <b>{esc(movie['title'])}</b>\n"
                f"{'─' * 28}\n"
                f"✅ Kino muvaffaqiyatli yuklandi!\n"
                f"💫 Sotib olingan kino\n\n"
                f"🤖 Bot: @{uname}"
            )
            from database import get_forward_protect
            await message.reply_video(
                video=movie["file_id"],
                caption=caption,
                parse_mode="HTML",
                protect_content=get_forward_protect()
            )
        else:
            # To'lov so'rovini yuborish
            balance = get_user_balance(user.id)
            price_uzs = movie["price_uzs"] if movie["price_uzs"] else 0

            buttons = []
            if movie["price"] > 0:
                buttons.append([InlineKeyboardButton(
                    f"⭐ Stars bilan sotib olish — {movie['price']} ⭐",
                    callback_data=f"buy|{code}"
                )])
            if price_uzs > 0:
                bal_label = f"💳 Balansdan ({price_uzs:,} UZS)"
                if balance < price_uzs:
                    bal_label += f" — yetarli emas ({balance:,} UZS)"
                buttons.append([InlineKeyboardButton(
                    bal_label,
                    callback_data=f"pay_balance|{code}"
                )])

            uzs_line = f"\n💳 Balansdan: <b>{price_uzs:,} UZS</b>" if price_uzs > 0 else ""
            await message.reply_text(
                f"🔒 <b>{esc(movie['title'])}</b>\n\n"
                f"Bu kino pulli hisoblanadi.\n"
                f"⭐ Stars narxi: <b>{movie['price']} Stars</b>{uzs_line}\n\n"
                f"💰 Sizning balansingiz: <b>{balance:,} UZS</b>\n\n"
                f"To'lov usulini tanlang:",
                parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup(buttons)
            )
    else:
        from database import get_forward_protect
        caption = (
            f"🎬 <b>{esc(movie['title'])}</b>\n"
            f"{'─' * 28}\n"
            f"✅ Kino muvaffaqiyatli yuklandi!\n\n"
            f"🤖 Bot: @{uname}"
        )
        await message.reply_video(
            video=movie["file_id"],
            caption=caption,
            parse_mode="HTML",
            protect_content=get_forward_protect()
        )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    upsert_user(u.id, u.username, u.full_name)

    # Ban tekshiruvi — adminlar bundan mustasno
    if not is_admin(u.id) and is_banned(u.id):
        await update.message.reply_text("⛔ Siz botdan foydalana olmaysiz.")
        return

    text = (update.message.text or "").strip()

    # Admin state — redirect
    if u.id in admin_state:
        from admin_handlers import handle_admin_input
        await handle_admin_input(update, context)
        return

    missing = await check_sub(u.id, context)
    if missing:
        if len(text) == 6 and text.isalnum():
            context.user_data["pending_code"] = text.upper()
        await send_sub_prompt(update.message, missing)
        return

    if len(text) == 6 and text.isalnum():
        await _send_movie_to_user(update.message, u, text, context)
    elif text.upper().startswith("PROMO") or (len(text) >= 3 and text.isalnum() and len(text) <= 20):
        # Promokod tekshiruvi
        promo = get_promo(text)
        if promo and promo["is_active"]:
            if has_used_promo(promo["id"], u.id):
                await update.message.reply_text(
                    "❌ Siz bu promokodni allaqachon ishlatgansiz.",
                    parse_mode="HTML"
                )
            elif promo["used_count"] >= promo["max_uses"]:
                await update.message.reply_text(
                    "❌ Bu promokod limiti tugagan.",
                    parse_mode="HTML"
                )
            else:
                ok = use_promo(promo["id"], u.id)
                if ok:
                    add_balance(u.id, promo["amount"])
                    new_balance = get_user_balance(u.id)
                    await update.message.reply_text(
                        f"🎟 <b>Promokod qabul qilindi!</b>\n\n"
                        f"💰 Hisobingizga <b>{promo['amount']:,} UZS</b> qo'shildi!\n"
                        f"💳 Yangi balansingiz: <b>{new_balance:,} UZS</b>",
                        parse_mode="HTML"
                    )
                else:
                    await update.message.reply_text("❌ Promokodni ishlatib bo'lmadi.")
        else:
            # Kino kodi ham emas, promo ham emas
            if len(text) != 6:
                await update.message.reply_text(
                    "🔍 Kino kodi 6 ta belgi bo'lishi kerak.\nMasalan: <code>AB12CD</code>",
                    parse_mode="HTML"
                )
    else:
        await update.message.reply_text(
            "🔍 Kino kodi 6 ta belgi bo'lishi kerak.\nMasalan: <code>AB12CD</code>",
            parse_mode="HTML"
        )


async def cmd_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi /promo <KOD> orqali promokod ishlatishi."""
    u = update.effective_user
    upsert_user(u.id, u.username, u.full_name)
    if is_banned(u.id):
        return
    args = context.args
    if not args:
        await update.message.reply_text(
            "🎟 <b>Promokod ishlatish</b>\n\n"
            "Ishlatish: /promo <code>KODINGIZ</code>\n"
            "Masalan: <code>/promo YANGI2025</code>",
            parse_mode="HTML"
        )
        return
    code = args[0].upper()
    promo = get_promo(code)
    if not promo or not promo["is_active"]:
        await update.message.reply_text("❌ Promokod topilmadi yoki faol emas.")
        return
    if has_used_promo(promo["id"], u.id):
        await update.message.reply_text("❌ Siz bu promokodni allaqachon ishlatgansiz.")
        return
    if promo["used_count"] >= promo["max_uses"]:
        await update.message.reply_text("❌ Bu promokod limiti tugagan.")
        return
    ok = use_promo(promo["id"], u.id)
    if ok:
        add_balance(u.id, promo["amount"])
        new_balance = get_user_balance(u.id)
        await update.message.reply_text(
            f"🎟 <b>Promokod qabul qilindi!</b>\n\n"
            f"💰 Hisobingizga <b>{promo['amount']:,} UZS</b> qo'shildi!\n"
            f"💳 Yangi balansingiz: <b>{new_balance:,} UZS</b>",
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text("❌ Promokodni ishlatib bo'lmadi.")


async def cmd_ref(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchining referal ma'lumotlari (/ref buyrug'i)."""
    u = update.effective_user
    upsert_user(u.id, u.username, u.full_name)
    if is_banned(u.id):
        return
    uname = await bot_username(context)
    ref_link = f"https://t.me/{uname}?start=ref_{u.id}"
    ref_row = get_user_ref_stats(u.id)
    ref_count = ref_row["ref_count"] if ref_row else 0
    reward = get_ref_reward()
    await update.message.reply_text(
        referral_text(ref_link, ref_count, reward),
        parse_mode="HTML",
        reply_markup=referral_kb(ref_link)
    )


async def on_user_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Foydalanuvchi callback handleri: my_refs / hisobim / back_home / pay_balance."""
    q = update.callback_query
    await q.answer()
    u = q.from_user

    if q.data == "my_refs":
        uname_bot = await bot_username(context)
        ref_link = f"https://t.me/{uname_bot}?start=ref_{u.id}"
        ref_row = get_user_ref_stats(u.id)
        ref_count = ref_row["ref_count"] if ref_row else 0
        reward = get_ref_reward()
        await q.edit_message_text(
            referral_text(ref_link, ref_count, reward),
            parse_mode="HTML",
            reply_markup=referral_kb(ref_link)
        )

    elif q.data == "hisobim":
        balance = get_user_balance(u.id)
        ref_row = get_user_ref_stats(u.id)
        ref_count = ref_row["ref_count"] if ref_row else 0
        reward = get_ref_reward()
        await q.edit_message_text(
            hisobim_text(balance, ref_count, reward),
            parse_mode="HTML",
            reply_markup=hisobim_kb()
        )

    elif q.data == "back_home":
        await q.edit_message_text(
            home_text(u),
            parse_mode="HTML",
            reply_markup=home_kb()
        )

    elif q.data.startswith("pay_balance|"):
        # UZS balansdan to'lash
        code = q.data.split("|", 1)[1]
        movie = get_movie_full(code)
        if not movie:
            await q.answer("❌ Kino topilmadi.", show_alert=True)
            return
        if has_purchased(u.id, code):
            await q.answer("✅ Allaqachon sotib olingansiz!", show_alert=True)
            return
        uzs_price = movie["price_uzs"] if movie["price_uzs"] else 0
        balance = get_user_balance(u.id)
        if balance < uzs_price:
            await q.answer(
                f"❌ Balans yetarli emas!\n"
                f"Kerak: {uzs_price:,} UZS\n"
                f"Mavjud: {balance:,} UZS",
                show_alert=True
            )
            return
        ok = deduct_balance(u.id, uzs_price)
        if not ok:
            await q.answer("❌ To'lov amalga oshmadi.", show_alert=True)
            return
        record_purchase(u.id, code, 0)
        uname_bot = await bot_username(context)
        caption = (
            f"🎬 <b>{esc(movie['title'])}</b>\n"
            f"{'─' * 28}\n"
            f"✅ Kino muvaffaqiyatli yuklandi!\n"
            f"💳 To'lov: {uzs_price:,} UZS (hisobdan)\n\n"
            f"🤖 Bot: @{uname_bot}"
        )
        await q.edit_message_text("✅ To'lov amalga oshdi! Kino yuklanmoqda...")
        from database import get_forward_protect
        await context.bot.send_video(
            chat_id=u.id,
            video=movie["file_id"],
            caption=caption,
            parse_mode="HTML",
            protect_content=get_forward_protect()
        )
