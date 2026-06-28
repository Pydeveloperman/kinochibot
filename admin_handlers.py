"""
👨‍💼 ADMIN HANDLERS — admin panel, bosqichma-bosqich kiritish (admin_state)
va admin tomonidan yuboriladigan barcha media/matn.

💰 Pul bilan ishlash ikki tomonlama:
   "🎁 Pul sovg'a qilish"  -> balansga QO'SHISH  (gift_uid / gift_amount)
   "➖ Pul ayirish"         -> balansdan AYIRISH   (deduct_uid / deduct_amount)
"""
import asyncio

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.error import TelegramError, BadRequest, Forbidden, ChatMigrated

from config import ADMIN_IDS, log
from database import (
    get_all_movies, get_movie_count, get_top_movies, get_total_views,
    get_user_count, get_today_users, get_channels, add_movie, delete_movie,
    rename_movie, get_movie_by_code, search_movies, get_all_active_user_ids,
    mark_blocked, get_user_info, ban_user, unban_user, get_admins, add_admin,
    remove_admin, get_paid_movie_count, get_total_revenue, get_recent_purchases,
    add_movie_paid, get_top_referrers, get_ref_reward, set_ref_reward,
    get_user_balance, add_balance, deduct_balance, get_all_promos, get_promo,
    create_promo, deactivate_promo, add_channel, remove_channel,
    get_forward_protect, toggle_forward_protect, is_admin, get_recent_users,
)
from utils import esc, bot_username, admin_state, BACK


# ─────────────────────────────────────────────
# ASOSIY PANEL
# ─────────────────────────────────────────────
def admin_kb():
    """Asosiy admin panel — 4 ta katigoriya tugmasi."""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📽️ Kontent boshqaruvi", callback_data="adm|cat_content")],
        [InlineKeyboardButton("📊 Analitika & Aloqa",   callback_data="adm|cat_analytics")],
        [InlineKeyboardButton("👥 Foydalanuvchi boshqaruvi", callback_data="adm|cat_users")],
        [InlineKeyboardButton("💰 Monetizatsiya & Pul",  callback_data="adm|cat_money")],
    ])


def kb_content() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("➕ Kino qo'shish",  callback_data="adm|add"),
            InlineKeyboardButton("📋 Kinolar",         callback_data="adm|list"),
        ],
        [
            InlineKeyboardButton("🗑 O'chirish",       callback_data="adm|delete"),
            InlineKeyboardButton("✏️ Tahrirlash",      callback_data="adm|rename"),
        ],
        [
            InlineKeyboardButton("🔍 Qidirish",        callback_data="adm|search"),
            InlineKeyboardButton("🔥 Top kinolar",     callback_data="adm|top"),
        ],
        [InlineKeyboardButton("🔙 Bosh menu", callback_data="adm|back")],
    ])


def kb_analytics() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("📊 Statistika",      callback_data="adm|stats"),
            InlineKeyboardButton("📢 Habar yuborish",  callback_data="adm|broadcast"),
        ],
        [
            InlineKeyboardButton("➕ Kanal qo'shish",  callback_data="adm|add_ch"),
            InlineKeyboardButton("📡 Kanallar",        callback_data="adm|channels"),
        ],
        [InlineKeyboardButton("🔙 Bosh menu", callback_data="adm|back")],
    ])


def kb_users() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="adm|users")],
        [InlineKeyboardButton("🚫 Ban/Unban",        callback_data="adm|ban")],
        [InlineKeyboardButton("📤 Kinoni foydalanuvchiga yubor", callback_data="adm|send_movie")],
        [InlineKeyboardButton("🔙 Bosh menu", callback_data="adm|back")],
    ])


def kb_money() -> InlineKeyboardMarkup:
    protect = get_forward_protect()
    protect_label = "🔒 Forward: O'chiq" if protect else "🔓 Forward: Yoqiq"
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(protect_label,        callback_data="adm|toggle_protect"),
            InlineKeyboardButton("💰 Pulli kinolar",   callback_data="adm|paid_movies"),
        ],
        [
            InlineKeyboardButton("👨‍💼 Adminlar boshqaruvi", callback_data="adm|admins"),
            InlineKeyboardButton("🔗 Referal statistika",   callback_data="adm|ref_stats"),
        ],
        [
            InlineKeyboardButton("🎁 Pul qo'shish",   callback_data="adm|gift_balance"),
            InlineKeyboardButton("➖ Pul ayirish",     callback_data="adm|deduct_balance"),
        ],
        [InlineKeyboardButton("🎟 Promokodlar",       callback_data="adm|promos")],
        [InlineKeyboardButton("🔙 Bosh menu",         callback_data="adm|back")],
    ])


CATEGORY_TITLES = {
    "cat_content":   "📽️ <b>Kontent boshqaruvi</b>\n\nKerakli bo'limni tanlang:",
    "cat_analytics": "📊 <b>Analitika &amp; Aloqa</b>\n\nKerakli bo'limni tanlang:",
    "cat_users":     "👥 <b>Foydalanuvchi boshqaruvi</b>\n\nKerakli bo'limni tanlang:",
    "cat_money":     "💰 <b>Monetizatsiya &amp; Pul</b>\n\nKerakli bo'limni tanlang:",
}
CATEGORY_KB = {
    "cat_content":   kb_content,
    "cat_analytics": kb_analytics,
    "cat_users":     kb_users,
    "cat_money":     kb_money,
}

# Har bir submenu uchun "🔙 Orqaga" tugmasi — submenuga qaytadi (bosh menuga emas)
BACK_CONTENT   = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_content")]])
BACK_ANALYTICS = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_analytics")]])
BACK_USERS     = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_users")]])
BACK_MONEY     = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_money")]])


async def show_menu(target, edit=False):
    protect = get_forward_protect()
    protect_status = "🔒 Yoqiq (himoyalangan)" if protect else "🔓 O'chiq (erkin)"
    text = (
        f"👨‍💼 <b>Admin Panel</b>\n\n"
        f"📦 Kinolar: <b>{get_movie_count()}</b> ta\n"
        f"👥 Foydalanuvchilar: <b>{get_user_count()}</b> ta\n"
        f"📢 Obuna kanallar: <b>{len(get_channels())}</b> ta\n"
        f"🔐 Forward/Saqlash: <b>{protect_status}</b>"
    )
    if edit:
        try:
            await target.edit_text(text, parse_mode="HTML", reply_markup=admin_kb())
        except BadRequest:
            pass
    else:
        await target.reply_text(text, parse_mode="HTML", reply_markup=admin_kb())


async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ Sizda admin huquqi yo'q.")
        return
    await show_menu(update.message)


# ─────────────────────────────────────────────
# ADMIN CALLBACK — tugmalar
# ─────────────────────────────────────────────
async def on_admin_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    await q.answer()

    if not is_admin(uid):
        await q.edit_message_text("❌ Ruxsat yo'q.")
        return

    _, action = q.data.split("|", 1)

    if action == "back":
        await show_menu(q.message, edit=True)

    elif action in CATEGORY_TITLES:
        await q.edit_message_text(
            CATEGORY_TITLES[action],
            parse_mode="HTML",
            reply_markup=CATEGORY_KB[action]()
        )

    elif action == "add":
        admin_state[uid] = {"step": "video", "data": {}}
        await q.edit_message_text(
            "🎬 <b>Kino qo'shish — 1/2</b>\n\nVideo faylni yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "list":
        movies = get_all_movies(25)
        if not movies:
            await q.edit_message_text("📭 Hozircha kinolar yo'q.", reply_markup=BACK_CONTENT)
            return
        rows = "\n".join(
            f"{i}. <code>{r['code']}</code> — {esc(r['title'])} 👁 {r['views']}"
            for i, r in enumerate(movies, 1)
        )
        total = get_movie_count()
        note = f"\n<i>... jami {total} ta</i>" if total > 25 else ""
        await q.edit_message_text(
            f"📋 <b>So'nggi {min(total,25)} ta kino:</b>\n\n{rows}{note}",
            parse_mode="HTML", reply_markup=BACK_CONTENT
        )

    elif action == "delete":
        admin_state[uid] = {"step": "delete_code", "data": {}}
        await q.edit_message_text(
            "🗑 <b>Kino o'chirish</b>\n\nO'chiriladigan kino kodini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "rename":
        admin_state[uid] = {"step": "rename_code", "data": {}}
        await q.edit_message_text(
            "✏️ <b>Kino nomini tahrirlash</b>\n\nKino kodini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "search":
        admin_state[uid] = {"step": "search_q", "data": {}}
        await q.edit_message_text(
            "🔍 <b>Kino qidirish</b>\n\nKino nomini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "top":
        movies = get_top_movies(10)
        if not movies:
            await q.edit_message_text("📭 Hozircha kinolar yo'q.", reply_markup=BACK_CONTENT)
            return
        rows = "\n".join(
            f"{i}. <code>{r['code']}</code> — {esc(r['title'])} 👁 {r['views']}"
            for i, r in enumerate(movies, 1)
        )
        await q.edit_message_text(
            f"🔥 <b>Top 10 kino (ko'rishlar bo'yicha):</b>\n\n{rows}",
            parse_mode="HTML", reply_markup=BACK_CONTENT
        )

    elif action == "stats":
        await q.edit_message_text(
            f"📊 <b>Statistika</b>\n\n"
            f"📦 Kinolar: <b>{get_movie_count()}</b> ta\n"
            f"👁 Jami ko'rishlar: <b>{get_total_views()}</b>\n"
            f"👥 Foydalanuvchilar: <b>{get_user_count()}</b> ta\n"
            f"🆕 Bugun qo'shildi: <b>{get_today_users()}</b> ta\n"
            f"📢 Kanallar: <b>{len(get_channels())}</b> ta\n"
            f"👤 Adminlar: <b>{len(ADMIN_IDS)}</b> ta",
            parse_mode="HTML", reply_markup=BACK_ANALYTICS
        )

    elif action == "broadcast":
        admin_state[uid] = {"step": "broadcast", "data": {}}
        await q.edit_message_text(
            "📢 <b>Habar yuborish</b>\n\n"
            "Barcha foydalanuvchilarga yuboriladigan xabarni yuboring.\n"
            "✅ Matn, rasm, video, audio, sticker — istalgan media\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "ban":
        admin_state[uid] = {"step": "ban_uid", "data": {}}
        await q.edit_message_text(
            "🚫 <b>Ban / Unban</b>\n\n"
            "Foydalanuvchi ID sini yuboring.\n"
            "Agar ban bo'lgan bo'lsa — unban qilinadi.\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "send_movie":
        admin_state[uid] = {"step": "send_movie_code", "data": {}}
        await q.edit_message_text(
            "📤 <b>Kinoni foydalanuvchiga yubor</b>\n\n"
            "Avval kino kodini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "toggle_protect":
        new_state = toggle_forward_protect()
        status = "🔒 <b>Yoqildi</b> — foydalanuvchilar kinoni forward va saqlay olmaydi." \
                 if new_state else \
                 "🔓 <b>O'chirildi</b> — foydalanuvchilar kinoni forward va saqlay oladi."
        await q.answer(
            "Forward himoyasi yoqildi ✅" if new_state else "Forward himoyasi o'chirildi ❎",
            show_alert=True
        )
        await q.edit_message_text(
            CATEGORY_TITLES["cat_money"],
            parse_mode="HTML",
            reply_markup=kb_money()
        )

    elif action == "admins":
        db_admins = get_admins()
        lines = []
        for i, a in enumerate(db_admins, 1):
            uname = f"@{a['username']}" if a['username'] else "—"
            lines.append(
                f"{i}. {esc(a['full_name'])} ({uname})\n"
                f"   🆔 <code>{a['user_id']}</code> | {str(a['added_at'])[:10]}"
            )
        superadmins = "\n".join(f"• <code>{aid}</code>" for aid in ADMIN_IDS)
        text = (
            f"👨‍💼 <b>Adminlar boshqaruvi</b>\n\n"
            f"🔑 <b>Super adminlar (config):</b>\n{superadmins}\n\n"
        )
        if lines:
            text += f"➕ <b>Qo'shilgan adminlar ({len(db_admins)} ta):</b>\n" + "\n".join(lines)
        else:
            text += "➕ <b>Qo'shilgan adminlar:</b> yo'q"
        kb = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("➕ Admin qo'shish", callback_data="adm|add_admin"),
                InlineKeyboardButton("➖ Admin o'chirish", callback_data="adm|del_admin"),
            ],
            [InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_money")],
        ])
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)

    elif action == "add_admin":
        if uid not in ADMIN_IDS:
            await q.answer("❌ Faqat super admin yangi admin qo'sha oladi!", show_alert=True)
            return
        admin_state[uid] = {"step": "add_admin_id", "data": {}}
        await q.edit_message_text(
            "👨‍💼 <b>Admin qo'shish</b>\n\n"
            "Yangi admin Telegram ID sini yuboring.\n"
            "<i>Foydalanuvchi avval botdan foydalangan bo'lishi kerak.</i>\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "del_admin":
        if uid not in ADMIN_IDS:
            await q.answer("❌ Faqat super admin adminni o'chira oladi!", show_alert=True)
            return
        db_admins = get_admins()
        if not db_admins:
            await q.answer("❌ O'chiriladigan admin yo'q.", show_alert=True)
            return
        admin_state[uid] = {"step": "del_admin_id", "data": {}}
        lines = "\n".join(
            f"• <code>{a['user_id']}</code> — {esc(a['full_name'])}"
            for a in db_admins
        )
        await q.edit_message_text(
            f"➖ <b>Admin o'chirish</b>\n\n"
            f"Mavjud adminlar:\n{lines}\n\n"
            f"O'chiriladigan admin ID sini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "paid_movies":
        paid_count = get_paid_movie_count()
        revenue = get_total_revenue()
        purchases = get_recent_purchases(8)
        lines = []
        for p in purchases:
            lines.append(
                f"• <code>{p['movie_code']}</code> {esc(p['title'][:20])} "
                f"— {p['stars']}⭐ | ID: <code>{p['user_id']}</code>"
            )
        sales_text = "\n".join(lines) if lines else "Hozircha sotuvlar yo'q."
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Pulli kino qo'shish", callback_data="adm|add_paid")],
            [InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_money")],
        ])
        await q.edit_message_text(
            f"💰 <b>Pulli kinolar</b>\n\n"
            f"🎬 Pulli kinolar soni: <b>{paid_count}</b> ta\n"
            f"💫 Jami daromad: <b>{revenue} ⭐ Stars</b>\n\n"
            f"📋 <b>So'nggi sotuvlar:</b>\n{sales_text}",
            parse_mode="HTML", reply_markup=kb
        )

    elif action == "add_paid":
        admin_state[uid] = {"step": "paid_video", "data": {}}
        await q.edit_message_text(
            "💰 <b>Pulli kino qo'shish — 1/4</b>\n\n"
            "Video faylni yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "ref_stats":
        top = get_top_referrers(10)
        reward = get_ref_reward()
        if not top:
            text = f"📭 Hozircha referallar yo'q.\n\n💰 Har referal uchun mukofot: <b>{reward:,} UZS</b>"
        else:
            lines = []
            for i, r in enumerate(top, 1):
                uname = f"@{r['username']}" if r['username'] else esc(r['full_name'])
                lines.append(
                    f"{i}. {uname} — <b>{r['ref_count']}</b> ta | "
                    f"💳 {r['balance']:,} UZS"
                )
            text = (
                f"🔗 <b>Referal statistika</b>\n\n"
                f"💰 Har referal mukofoti: <b>{reward:,} UZS</b>\n\n"
                f"👥 Top referralchilar:\n" + "\n".join(lines)
            )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✏️ Mukofot narxini o'zgartirish", callback_data="adm|set_ref_reward")],
            [InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_money")],
        ])
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)

    elif action == "set_ref_reward":
        reward = get_ref_reward()
        admin_state[uid] = {"step": "set_ref_reward", "data": {}}
        await q.edit_message_text(
            f"💰 <b>Referal mukofot narxini o'zgartirish</b>\n\n"
            f"Joriy narx: <b>{reward:,} UZS</b>\n\n"
            f"Yangi narxni yuboring (faqat raqam, masalan: <code>10000</code>):\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pul qo'shish (sovg'a) ──
    elif action == "gift_balance":
        admin_state[uid] = {"step": "gift_uid", "data": {}}
        await q.edit_message_text(
            "🎁 <b>Foydalanuvchiga pul qo'shish</b>\n\n"
            "Foydalanuvchi Telegram ID sini yuboring:\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pul ayirish (yangi) ──
    elif action == "deduct_balance":
        admin_state[uid] = {"step": "deduct_uid", "data": {}}
        await q.edit_message_text(
            "➖ <b>Foydalanuvchidan pul ayirish</b>\n\n"
            "Foydalanuvchi Telegram ID sini yuboring:\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "promos":
        promos = get_all_promos()
        if not promos:
            text = "🎟 <b>Promokodlar</b>\n\nHozircha promokodlar yo'q."
        else:
            lines = []
            for p in promos:
                status = "✅" if p["is_active"] else "❌"
                lines.append(
                    f"{status} <code>{p['code']}</code> — {p['amount']:,} UZS "
                    f"({p['used_count']}/{p['max_uses']} marta)"
                )
            text = f"🎟 <b>Promokodlar ({len(promos)} ta):</b>\n\n" + "\n".join(lines)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Promokod yaratish", callback_data="adm|create_promo")],
            [InlineKeyboardButton("❌ Promokodni o'chirish", callback_data="adm|del_promo")],
            [InlineKeyboardButton("🔙 Orqaga", callback_data="adm|cat_money")],
        ])
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=kb)

    elif action == "create_promo":
        admin_state[uid] = {"step": "promo_code", "data": {}}
        await q.edit_message_text(
            "🎟 <b>Promokod yaratish — 1/3</b>\n\n"
            "Promokod matnini kiriting (harflar va raqamlar):\n"
            "Masalan: <code>YANGI2025</code> yoki <code>VIP100</code>\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "del_promo":
        admin_state[uid] = {"step": "del_promo_code", "data": {}}
        await q.edit_message_text(
            "❌ <b>Promokodni o'chirish</b>\n\n"
            "O'chirilishi kerak bo'lgan promokod matnini yuboring:\n\n"
            "/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "add_ch":
        admin_state[uid] = {"step": "add_channel", "data": {}}
        await q.edit_message_text(
            "📢 <b>Kanal qo'shish</b>\n\n"
            "Kanal username yoki ID sini yuboring.\n"
            "Masalan: <code>@mening_kanalim</code> yoki <code>-1001234567890</code>\n\n"
            "⚠️ Bot kanalda admin bo'lishi shart!\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    elif action == "channels":
        channels = get_channels()
        if not channels:
            text = "📭 Majburiy obuna kanallari yo'q."
        else:
            rows = "\n".join(
                f"{i}. {esc(r['channel_name'])} (<code>{r['channel_id']}</code>)"
                for i, r in enumerate(channels, 1)
            )
            text = (
                f"📡 <b>Majburiy obuna kanallar:</b>\n\n{rows}\n\n"
                f"O'chirish: /delchannel &lt;channel_id&gt;"
            )
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=BACK_ANALYTICS)

    elif action == "users":
        users = get_recent_users(15)
        total = get_user_count()
        if not users:
            await q.edit_message_text("📭 Hozircha foydalanuvchilar yo'q.", reply_markup=BACK_USERS)
            return
        lines = []
        for r in users:
            uname  = f"@{r['username']}" if r['username'] else "—"
            status = "🚫" if r['is_blocked'] else "✅"
            lines.append(
                f"{status} {esc(r['full_name'])} ({uname})\n"
                f"   <code>{r['id']}</code> | {str(r['joined_at'])[:10]}"
            )
        text = f"👥 <b>So'nggi foydalanuvchilar (jami: {total}):</b>\n\n" + "\n".join(lines)
        await q.edit_message_text(text, parse_mode="HTML", reply_markup=BACK_USERS)


# ─────────────────────────────────────────────
# ADMIN INPUT — bosqichma-bosqich matn/media qabul qilish
# ─────────────────────────────────────────────
async def handle_admin_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    state = admin_state.get(uid)
    if not state:
        return
    step = state["step"]
    msg  = update.message

    # ── Video yuklash ──
    if step == "video":
        if msg.video:
            state["data"]["file_id"] = msg.video.file_id
            state["step"] = "title"
            await msg.reply_text(
                "✅ Video qabul qilindi!\n\n📝 <b>2/2 — Kino nomini yuboring:</b>\n\n/cancel — bekor qilish",
                parse_mode="HTML"
            )
        else:
            await msg.reply_text("❗ Video fayl yuboring.")

    # ── Pulli video yuklash ──
    elif step == "paid_video":
        if msg.video:
            state["data"]["file_id"] = msg.video.file_id
            state["step"] = "paid_title"
            await msg.reply_text(
                "✅ Video qabul qilindi!\n\n📝 <b>2/4 — Kino nomini yuboring:</b>\n\n/cancel — bekor qilish",
                parse_mode="HTML"
            )
        else:
            await msg.reply_text("❗ Video fayl yuboring.")

    # ── Pulli kino nomi ──
    elif step == "paid_title":
        title = (msg.text or "").strip()
        if not title:
            await msg.reply_text("❗ Nom bo'sh bo'lmasin.")
            return
        state["data"]["title"] = title
        state["step"] = "paid_price"
        await msg.reply_text(
            f"✅ Nom: <b>{esc(title)}</b>\n\n"
            f"⭐ <b>3/4 — Stars narxini yuboring (Telegram Stars miqdori):</b>\n"
            f"Masalan: <code>50</code> (minimal 1, maksimal 2500)\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pulli kino Stars narxi ──
    elif step == "paid_price":
        price_str = (msg.text or "").strip()
        if not price_str.isdigit() or not (1 <= int(price_str) <= 2500):
            await msg.reply_text("❗ Narx 1 dan 2500 gacha bo'lgan son bo'lishi kerak.")
            return
        state["data"]["price"] = int(price_str)
        state["step"] = "paid_price_uzs"
        await msg.reply_text(
            f"✅ Stars narxi: <b>{state['data']['price']} ⭐</b>\n\n"
            f"💳 <b>4/4 — Referal balansi uchun UZS narxini yuboring:</b>\n"
            f"(Foydalanuvchi yig'ilgan referral puli bilan ham sotib olishi uchun)\n"
            f"Masalan: <code>50000</code>\n\n"
            f"Agar balansdan sotib olish kerak bo'lmasa — <code>0</code> yuboring.\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pulli kino UZS narxi ──
    elif step == "paid_price_uzs":
        uzs_str = (msg.text or "").strip()
        if not uzs_str.isdigit():
            await msg.reply_text("❗ Faqat raqam kiriting (0 yoki ijobiy son).")
            return
        price_uzs = int(uzs_str)
        price = state["data"]["price"]
        title = state["data"]["title"]
        file_id = state["data"]["file_id"]
        code = add_movie_paid(title, file_id, uid, price, price_uzs)
        del admin_state[uid]
        uname = await bot_username(context)
        deep_link = f"https://t.me/{uname}?start={code}"
        uzs_line = f"\n💳 Balansdan narxi: <b>{price_uzs:,} UZS</b>" if price_uzs > 0 else "\n💳 Balansdan sotib olish: <b>o'chirilgan</b>"
        await msg.reply_text(
            f"✅ <b>Pulli kino qo'shildi!</b>\n\n"
            f"🎬 Nomi: <b>{esc(title)}</b>\n"
            f"⭐ Stars narxi: <b>{price} Stars</b>{uzs_line}\n"
            f"🔑 Kodi: <code>{code}</code>\n"
            f"🔗 Deep link: {deep_link}",
            parse_mode="HTML", reply_markup=BACK_MONEY
        )

    # ── Kino nomi ──
    elif step == "title":
        title = (msg.text or "").strip()
        if not title:
            await msg.reply_text("❗ Nom bo'sh bo'lmasin.")
            return
        code = add_movie(title, state["data"]["file_id"], uid)
        del admin_state[uid]
        await msg.reply_text(
            f"✅ <b>Kino qo'shildi!</b>\n\n"
            f"🎬 Nomi: <b>{esc(title)}</b>\n"
            f"🔑 Kodi: <code>{code}</code>\n\n"
            f"Foydalanuvchilar ushbu kodni yuborib kinoni ko'radi.",
            parse_mode="HTML", reply_markup=BACK_CONTENT
        )

    # ── O'chirish ──
    elif step == "delete_code":
        code = (msg.text or "").strip().upper()
        ok = delete_movie(code)
        del admin_state[uid]
        text = (f"✅ <code>{code}</code> kodli kino o'chirildi."
                if ok else f"❌ <code>{code}</code> kodli kino topilmadi.")
        await msg.reply_text(text, parse_mode="HTML", reply_markup=BACK_CONTENT)

    # ── Tahrirlash 1/2 ──
    elif step == "rename_code":
        code = (msg.text or "").strip().upper()
        row = get_movie_by_code(code)
        if not row:
            await msg.reply_text(
                f"❌ <code>{esc(code)}</code> kodi topilmadi. Qayta yuboring.",
                parse_mode="HTML"
            )
            return
        state["data"]["rename_code"] = code
        state["step"] = "rename_title"
        await msg.reply_text(
            f"✏️ <b>Joriy nomi:</b> {esc(row['title'])}\n\n"
            f"Yangi nomni yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Tahrirlash 2/2 ──
    elif step == "rename_title":
        new_title = (msg.text or "").strip()
        if not new_title:
            await msg.reply_text("❗ Nom bo'sh bo'lmasin.")
            return
        code = state["data"]["rename_code"]
        rename_movie(code, new_title)
        del admin_state[uid]
        await msg.reply_text(
            f"✅ <b>Nom o'zgartirildi!</b>\n\n"
            f"🔑 Kod: <code>{code}</code>\n"
            f"📝 Yangi nom: <b>{esc(new_title)}</b>",
            parse_mode="HTML", reply_markup=BACK_CONTENT
        )

    # ── Qidirish ──
    elif step == "search_q":
        q_text = (msg.text or "").strip()
        if not q_text:
            await msg.reply_text("❗ Qidiruv so'zini kiriting.")
            return
        del admin_state[uid]
        results = search_movies(q_text)
        if not results:
            text = f"🔍 <b>'{esc(q_text)}'</b> bo'yicha hech narsa topilmadi."
        else:
            rows = "\n".join(
                f"• <code>{r['code']}</code> — {esc(r['title'])} 👁 {r['views']}"
                for r in results
            )
            text = f"🔍 <b>'{esc(q_text)}'</b> bo'yicha natijalar:\n\n{rows}"
        await msg.reply_text(text, parse_mode="HTML", reply_markup=BACK_CONTENT)

    # ── Broadcast ──
    elif step == "broadcast":
        from_chat_id = msg.chat_id
        message_id   = msg.message_id
        reply_markup = msg.reply_markup  # InlineKeyboardMarkup yoki None

        del admin_state[uid]

        user_ids = get_all_active_user_ids()
        total = len(user_ids)
        if total == 0:
            await msg.reply_text("📭 Aktiv foydalanuvchilar yo'q.", reply_markup=BACK_ANALYTICS)
            return

        progress = await msg.reply_text(f"📤 Yuborilmoqda... 0/{total}")
        success = 0
        failed  = 0

        for i, chat_id in enumerate(user_ids, 1):
            try:
                if reply_markup:
                    # Inline tugmali xabar — forward orqali yuboramiz (tugmalar saqlanadi)
                    await context.bot.forward_message(
                        chat_id=chat_id,
                        from_chat_id=from_chat_id,
                        message_id=message_id
                    )
                else:
                    # Oddiy xabar — copy_message (forward belgisi chiqmaydi)
                    await context.bot.copy_message(
                        chat_id=chat_id,
                        from_chat_id=from_chat_id,
                        message_id=message_id
                    )
                success += 1
            except Forbidden:
                mark_blocked(chat_id)
                failed += 1
            except (BadRequest, ChatMigrated):
                failed += 1
            except TelegramError as e:
                log.warning("Broadcast xato %s: %s", chat_id, e)
                failed += 1

            if i % 20 == 0 or i == total:
                try:
                    await progress.edit_text(f"📤 Yuborilmoqda... {i}/{total}")
                except BadRequest:
                    pass

            # Telegram rate limit: ~30 msg/s
            await asyncio.sleep(0.035)

        await progress.edit_text(
            f"✅ <b>Broadcast yakunlandi!</b>\n\n"
            f"✔️ Muvaffaqiyatli: <b>{success}</b> ta\n"
            f"❌ Bloklaganlar/xato: <b>{failed}</b> ta\n"
            f"📊 Jami: <b>{total}</b> ta",
            parse_mode="HTML", reply_markup=BACK_ANALYTICS
        )

    # ── Ban/Unban ──
    elif step == "ban_uid":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        if target_uid in ADMIN_IDS:
            await msg.reply_text("❌ Adminni ban qilib bo'lmaydi.")
            return
        del admin_state[uid]
        user = get_user_info(target_uid)
        if not user:
            await msg.reply_text(
                f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.\n"
                f"Foydalanuvchi avval botdan foydalanishi kerak.",
                parse_mode="HTML", reply_markup=BACK_USERS
            )
            return
        if user["is_blocked"]:
            unban_user(target_uid)
            action_text, icon = "Unban qilindi", "🟢"
        else:
            ban_user(target_uid)
            action_text, icon = "Ban qilindi", "🔴"
        uname = f"@{user['username']}" if user['username'] else "—"
        await msg.reply_text(
            f"{icon} <b>{action_text}</b>\n\n"
            f"👤 {esc(user['full_name'])} ({uname})\n"
            f"🆔 <code>{target_uid}</code>",
            parse_mode="HTML", reply_markup=BACK_USERS
        )

    # ── Kinoni yubor 1/2: kod ──
    elif step == "send_movie_code":
        code = (msg.text or "").strip().upper()
        row = get_movie_by_code(code)
        if not row:
            await msg.reply_text(
                f"❌ <code>{esc(code)}</code> kodi topilmadi.",
                parse_mode="HTML"
            )
            return
        state["data"]["send_file_id"] = row["file_id"]
        state["data"]["send_title"]   = row["title"]
        state["step"] = "send_movie_uid"
        await msg.reply_text(
            f"✅ Kino: <b>{esc(row['title'])}</b>\n\n"
            f"Foydalanuvchi Telegram ID sini yuboring:\n\n/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Kinoni yubor 2/2: user ID ──
    elif step == "send_movie_uid":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        del admin_state[uid]
        uname_bot = await bot_username(context)
        try:
            caption = (
                f"🎬 <b>{esc(state['data']['send_title'])}</b>\n"
                f"{'─' * 28}\n"
                f"✅ Kino muvaffaqiyatli yuklandi!\n\n"
                f"🤖 Bot: @{uname_bot}"
            )
            await context.bot.send_video(
                chat_id=target_uid,
                video=state["data"]["send_file_id"],
                caption=caption,
                parse_mode="HTML",
                protect_content=get_forward_protect()
            )
            await msg.reply_text(
                f"✅ <b>{esc(state['data']['send_title'])}</b>\n"
                f"→ <code>{target_uid}</code> ga yuborildi.",
                parse_mode="HTML", reply_markup=BACK_USERS
            )
        except TelegramError as e:
            await msg.reply_text(
                f"❌ Yuborib bo'lmadi:\n<code>{esc(str(e))}</code>",
                parse_mode="HTML", reply_markup=BACK_USERS
            )

    # ── Admin qo'shish ──
    elif step == "add_admin_id":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        if target_uid in ADMIN_IDS:
            await msg.reply_text("⚠️ Bu foydalanuvchi allaqachon super admin.")
            return
        del admin_state[uid]
        user = get_user_info(target_uid)
        if not user:
            await msg.reply_text(
                f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.\n"
                f"Foydalanuvchi avval botdan foydalanishi kerak.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )
            return
        ok = add_admin(target_uid, user["username"], user["full_name"], uid)
        uname = f"@{user['username']}" if user['username'] else "—"
        if ok:
            await msg.reply_text(
                f"✅ <b>Admin qo'shildi!</b>\n\n"
                f"👤 {esc(user['full_name'])} ({uname})\n"
                f"🆔 <code>{target_uid}</code>",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )
        else:
            await msg.reply_text(
                f"⚠️ <code>{target_uid}</code> allaqachon admin.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )

    # ── Admin o'chirish ──
    elif step == "del_admin_id":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        if target_uid in ADMIN_IDS:
            await msg.reply_text("❌ Super adminni o'chirib bo'lmaydi.")
            return
        del admin_state[uid]
        ok = remove_admin(target_uid)
        if ok:
            await msg.reply_text(
                f"✅ <code>{target_uid}</code> adminlikdan olindi.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )
        else:
            await msg.reply_text(
                f"❌ <code>{target_uid}</code> adminlar ro'yxatida topilmadi.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )

    # ── Pul qo'shish (sovg'a): user ID ──
    elif step == "gift_uid":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        user = get_user_info(target_uid)
        if not user:
            await msg.reply_text(
                f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.",
                parse_mode="HTML"
            )
            return
        state["data"]["gift_uid"] = target_uid
        state["data"]["gift_name"] = user["full_name"] or str(target_uid)
        state["step"] = "gift_amount"
        uname = f"@{user['username']}" if user['username'] else esc(user['full_name'])
        cur_balance = get_user_balance(target_uid)
        await msg.reply_text(
            f"✅ Foydalanuvchi: <b>{uname}</b>\n"
            f"💳 Joriy balansi: <b>{cur_balance:,} UZS</b>\n\n"
            f"🎁 Necha UZS qo'shasiz? (faqat raqam):\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pul qo'shish (sovg'a): miqdor ──
    elif step == "gift_amount":
        inp = (msg.text or "").strip()
        if not inp.isdigit() or int(inp) < 100:
            await msg.reply_text("❗ Kamida 100 UZS kiriting.")
            return
        amount = int(inp)
        target_uid = state["data"]["gift_uid"]
        gift_name = state["data"]["gift_name"]
        del admin_state[uid]
        add_balance(target_uid, amount)
        new_balance = get_user_balance(target_uid)
        try:
            await context.bot.send_message(
                chat_id=target_uid,
                text=(
                    f"🎁 <b>Hisobingizga pul qo'shildi!</b>\n\n"
                    f"💰 Miqdor: <b>{amount:,} UZS</b>\n"
                    f"💳 Yangi balans: <b>{new_balance:,} UZS</b>"
                ),
                parse_mode="HTML"
            )
        except TelegramError:
            pass
        await msg.reply_text(
            f"✅ <b>Pul qo'shildi!</b>\n\n"
            f"👤 Foydalanuvchi: {esc(gift_name)} (<code>{target_uid}</code>)\n"
            f"🎁 Qo'shildi: <b>{amount:,} UZS</b>\n"
            f"💳 Yangi balansi: <b>{new_balance:,} UZS</b>",
            parse_mode="HTML", reply_markup=BACK_MONEY
        )

    # ── Pul ayirish: user ID (yangi) ──
    elif step == "deduct_uid":
        inp = (msg.text or "").strip()
        if not inp.lstrip("-").isdigit():
            await msg.reply_text("❗ To'g'ri Telegram ID yuboring (faqat raqam).")
            return
        target_uid = int(inp)
        user = get_user_info(target_uid)
        if not user:
            await msg.reply_text(
                f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.",
                parse_mode="HTML"
            )
            return
        cur_balance = get_user_balance(target_uid)
        state["data"]["deduct_uid"] = target_uid
        state["data"]["deduct_name"] = user["full_name"] or str(target_uid)
        state["step"] = "deduct_amount"
        uname = f"@{user['username']}" if user['username'] else esc(user['full_name'])
        await msg.reply_text(
            f"✅ Foydalanuvchi: <b>{uname}</b>\n"
            f"💳 Joriy balansi: <b>{cur_balance:,} UZS</b>\n\n"
            f"➖ Necha UZS ayirasiz? (faqat raqam):\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Pul ayirish: miqdor (yangi) ──
    elif step == "deduct_amount":
        inp = (msg.text or "").strip()
        if not inp.isdigit() or int(inp) < 1:
            await msg.reply_text("❗ Kamida 1 UZS kiriting.")
            return
        amount = int(inp)
        target_uid = state["data"]["deduct_uid"]
        deduct_name = state["data"]["deduct_name"]
        cur_balance = get_user_balance(target_uid)
        if amount > cur_balance:
            await msg.reply_text(
                f"❗ Balansda yetarli mablag' yo'q.\n"
                f"💳 Joriy balans: <b>{cur_balance:,} UZS</b>\n\n"
                f"Kamroq miqdor kiriting yoki /cancel bosing.",
                parse_mode="HTML"
            )
            return
        del admin_state[uid]
        deduct_balance(target_uid, amount)
        new_balance = get_user_balance(target_uid)
        try:
            await context.bot.send_message(
                chat_id=target_uid,
                text=(
                    f"➖ <b>Hisobingizdan pul ayirildi</b>\n\n"
                    f"💰 Miqdor: <b>{amount:,} UZS</b>\n"
                    f"💳 Yangi balans: <b>{new_balance:,} UZS</b>"
                ),
                parse_mode="HTML"
            )
        except TelegramError:
            pass
        await msg.reply_text(
            f"✅ <b>Ayirildi!</b>\n\n"
            f"👤 Foydalanuvchi: {esc(deduct_name)} (<code>{target_uid}</code>)\n"
            f"➖ Ayirilgan: <b>{amount:,} UZS</b>\n"
            f"💳 Yangi balansi: <b>{new_balance:,} UZS</b>",
            parse_mode="HTML", reply_markup=BACK_MONEY
        )

    # ── Promokod yaratish: kod ──
    elif step == "promo_code":
        code = (msg.text or "").strip().upper()
        if not code or not code.replace("_", "").isalnum() or len(code) < 3 or len(code) > 20:
            await msg.reply_text("❗ Kod 3-20 ta harf/raqamdan iborat bo'lsin.")
            return
        existing = get_promo(code)
        if existing:
            await msg.reply_text(f"❗ <code>{code}</code> kodi allaqachon mavjud.", parse_mode="HTML")
            return
        state["data"]["promo_code"] = code
        state["step"] = "promo_amount"
        await msg.reply_text(
            f"✅ Kod: <code>{code}</code>\n\n"
            f"💰 <b>2/3 — Necha UZS berilsin?</b>\n"
            f"Masalan: <code>50000</code>\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Promokod yaratish: miqdor ──
    elif step == "promo_amount":
        inp = (msg.text or "").strip()
        if not inp.isdigit() or int(inp) < 100:
            await msg.reply_text("❗ Kamida 100 UZS kiriting.")
            return
        state["data"]["promo_amount"] = int(inp)
        state["step"] = "promo_maxuses"
        await msg.reply_text(
            f"✅ Miqdor: <b>{int(inp):,} UZS</b>\n\n"
            f"🔢 <b>3/3 — Necha marta ishlatish mumkin?</b>\n"
            f"Masalan: <code>1</code> (bir kishi) yoki <code>100</code> (100 kishi)\n\n"
            f"/cancel — bekor qilish",
            parse_mode="HTML"
        )

    # ── Promokod yaratish: max_uses ──
    elif step == "promo_maxuses":
        inp = (msg.text or "").strip()
        if not inp.isdigit() or int(inp) < 1:
            await msg.reply_text("❗ Kamida 1 kiriting.")
            return
        max_uses = int(inp)
        code = state["data"]["promo_code"]
        amount = state["data"]["promo_amount"]
        del admin_state[uid]
        ok = create_promo(code, amount, max_uses, uid)
        if ok:
            await msg.reply_text(
                f"✅ <b>Promokod yaratildi!</b>\n\n"
                f"🎟 Kod: <code>{code}</code>\n"
                f"💰 Miqdor: <b>{amount:,} UZS</b>\n"
                f"🔢 Ishlatish limiti: <b>{max_uses}</b> marta",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )
        else:
            await msg.reply_text("❌ Xato yuz berdi, qayta urinib ko'ring.", reply_markup=BACK_MONEY)

    # ── Promokodni o'chirish ──
    elif step == "del_promo_code":
        code = (msg.text or "").strip().upper()
        del admin_state[uid]
        ok = deactivate_promo(code)
        if ok:
            await msg.reply_text(
                f"✅ <code>{code}</code> promokodi o'chirildi.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )
        else:
            await msg.reply_text(
                f"❌ <code>{code}</code> promokodi topilmadi.",
                parse_mode="HTML", reply_markup=BACK_MONEY
            )

    # ── Referal mukofot narxi ──
    elif step == "set_ref_reward":
        inp = (msg.text or "").strip()
        if not inp.isdigit():
            await msg.reply_text("❗ Faqat butun son kiriting (masalan: <code>10000</code>).", parse_mode="HTML")
            return
        amount = int(inp)
        set_ref_reward(amount)
        del admin_state[uid]
        await msg.reply_text(
            f"✅ <b>Referal mukofot narxi yangilandi!</b>\n\n"
            f"💰 Yangi narx: <b>{amount:,} UZS</b>\n\n"
            f"Endi har yangi referal uchun shu miqdor taqdim etiladi.",
            parse_mode="HTML", reply_markup=BACK_MONEY
        )

    # ── Kanal qo'shish ──
    elif step == "add_channel":
        inp = (msg.text or "").strip()
        if not inp:
            await msg.reply_text("❗ Kanal ID sini kiriting.")
            return
        try:
            chat = await context.bot.get_chat(inp)
            link = chat.invite_link or inp
            name = chat.title or inp
            cid  = str(chat.id)
            ok   = add_channel(cid, name, link)
            del admin_state[uid]
            if ok:
                await msg.reply_text(
                    f"✅ <b>Kanal qo'shildi!</b>\n\n"
                    f"📢 Nomi: <b>{esc(name)}</b>\n"
                    f"🆔 ID: <code>{cid}</code>",
                    parse_mode="HTML", reply_markup=BACK_ANALYTICS
                )
            else:
                await msg.reply_text("⚠️ Bu kanal allaqachon mavjud.", reply_markup=BACK_ANALYTICS)
        except TelegramError as e:
            await msg.reply_text(
                f"❌ Kanal topilmadi yoki bot admin emas.\n\n<code>{esc(str(e))}</code>",
                parse_mode="HTML"
            )


# ─────────────────────────────────────────────
# ADMIN MEDIA HANDLER — broadcast uchun rasm/audio/sticker
# ─────────────────────────────────────────────
async def handle_admin_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in admin_state:
        return
    if admin_state[uid].get("step") == "broadcast":
        await handle_admin_input(update, context)


# ─────────────────────────────────────────────
# ADMIN COMMANDS
# ─────────────────────────────────────────────
async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid in admin_state:
        del admin_state[uid]
        await update.message.reply_text("❌ Bekor qilindi.\n\n/admin")
    else:
        await update.message.reply_text("Bekor qilinadigan narsa yo'q.")


async def cmd_delchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Ishlatish: /delchannel &lt;channel_id&gt;", parse_mode="HTML")
        return
    cid = context.args[0]
    ok  = remove_channel(cid)
    text = f"✅ <code>{cid}</code> o'chirildi." if ok else f"❌ <code>{cid}</code> topilmadi."
    await update.message.reply_text(text, parse_mode="HTML")
