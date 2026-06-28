"""
⚙️ Sozlamalar — token, adminlar, baza yo'li, logging.
Botning boshqa hech bir qismi bevosita os.environ yoki literal qiymatlardan
foydalanmaydi — hammasi shu fayldan import qilinadi.
"""
import logging

# ===================== SOZLAMALAR =====================
BOT_TOKEN = "8945081139:AAHGpoNoz4PAMaFyfBs2HGDLvoSxaTgjYQM"
ADMIN_IDS = [7044680542]
DB_PATH   = "movies.db"
# ======================================================

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO
)
log = logging.getLogger("kino_bot")
