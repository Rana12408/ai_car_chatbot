import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from app.database.connection import SessionLocal
from app.database.models import SentNotification, User, UserAlert
from app.services.matching_service import find_matches

MAX_MATCHES_TO_SEND = 5

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = update.effective_user.id
    username = update.effective_user.username

    db_session = SessionLocal()
    try:
        user = db_session.query(User).filter(User.telegram_id == telegram_id).first()
        if user is None:
            user = User(telegram_id=telegram_id, username=username)
            db_session.add(user)
            db_session.commit()
    finally:
        db_session.close()

    await update.message.reply_text(
        "Hos geldin! Ben araba ilani takip botuyum.\n\n"
        "/ara <marka> <model> <max_fiyat> <max_km> ile kriter kaydedebilirsin.\n"
        "Ornek: /ara BMW 216d 2200000 150000\n\n"
        "/listem ile kayitli kriterlerini gorebilirsin."
    )


async def ara(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args

    if len(args) != 4:
        await update.message.reply_text(
            "Format hatali. Kullanim:\n"
            "/ara <marka> <model> <max_fiyat> <max_km>\n"
            "Ornek: /ara BMW 216d 2200000 150000"
        )
        return

    brand, model, price_max_raw, km_max_raw = args

    try:
        price_max = int(price_max_raw)
        km_max = int(km_max_raw)
    except ValueError:
        await update.message.reply_text(
            "max_fiyat ve max_km sayi olmali.\n"
            "Ornek: /ara BMW 216d 2200000 150000"
        )
        return

    telegram_id = update.effective_user.id
    username = update.effective_user.username

    db_session = SessionLocal()
    try:
        user = db_session.query(User).filter(User.telegram_id == telegram_id).first()
        if user is None:
            user = User(telegram_id=telegram_id, username=username)
            db_session.add(user)
            db_session.flush()

        alert = UserAlert(
            user_id=user.id,
            brand=brand,
            model=model,
            price_max=price_max,
            km_max=km_max,
            is_active=True,
        )
        db_session.add(alert)
        db_session.commit()

        matches = find_matches(alert, db_session, min_score=70)

        new_matches = []
        for match in matches:
            already_sent = (
                db_session.query(SentNotification)
                .filter(
                    SentNotification.user_id == user.id,
                    SentNotification.listing_id == match["listing"].id,
                )
                .first()
            )
            if already_sent is None:
                new_matches.append(match)

        to_send = new_matches[:MAX_MATCHES_TO_SEND]
        remaining_count = len(new_matches) - len(to_send)

        send_payloads = [
            {
                "score": match["score"],
                "title": match["listing"].title,
                "price": match["listing"].price,
                "km": match["listing"].km,
                "year": match["listing"].year,
                "city": match["listing"].city,
                "url": match["listing"].url,
            }
            for match in to_send
        ]

        for match in to_send:
            db_session.add(
                SentNotification(user_id=user.id, listing_id=match["listing"].id)
            )
        db_session.commit()
    finally:
        db_session.close()

    await update.message.reply_text(
        f"Kriter kaydedildi:\n"
        f"Marka: {brand}\nModel: {model}\n"
        f"Max fiyat: {price_max}\nMax km: {km_max}"
    )

    if not send_payloads:
        await update.message.reply_text(
            "Su an uygun yeni ilan bulunamadi, yeni ilan geldiginde haber verecegim."
        )
        return

    for payload in send_payloads:
        await update.message.reply_text(
            f"🚗 Yeni eşleşme! (Puan: {payload['score']}/100)\n"
            f"{payload['title']}\n"
            f"Fiyat: {payload['price']} TL\n"
            f"KM: {payload['km']}\n"
            f"Yıl: {payload['year']}\n"
            f"Şehir: {payload['city']}\n"
            f"Link: {payload['url']}"
        )

    if remaining_count > 0:
        await update.message.reply_text(
            f"ve {remaining_count} ilan daha var, hepsini gormek icin /listem kullanabilirsin"
        )


async def listem(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    telegram_id = update.effective_user.id

    db_session = SessionLocal()
    try:
        user = db_session.query(User).filter(User.telegram_id == telegram_id).first()
        if user is None:
            await update.message.reply_text(
                "Once /start komutuyla kayit olmalisin."
            )
            return

        alerts = (
            db_session.query(UserAlert)
            .filter(UserAlert.user_id == user.id, UserAlert.is_active == True)  # noqa: E712
            .all()
        )

        if not alerts:
            await update.message.reply_text("Kayitli aktif kriterin yok.")
            return

        lines = [f"Toplam {len(alerts)} aktif kriterin var:\n"]
        for i, alert in enumerate(alerts, start=1):
            lines.append(
                f"{i}. Marka: {alert.brand or '-'} | Model: {alert.model or '-'} | "
                f"Max fiyat: {alert.price_max if alert.price_max is not None else '-'} | "
                f"Max km: {alert.km_max if alert.km_max is not None else '-'}"
            )

        await update.message.reply_text("\n".join(lines))
    finally:
        db_session.close()


def build_application() -> Application:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN .env dosyasinda tanimli degil")

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("ara", ara))
    application.add_handler(CommandHandler("listem", listem))

    return application


def run_bot() -> None:
    application = build_application()
    logger.info("Bot polling modunda basliyor...")
    application.run_polling()


if __name__ == "__main__":
    run_bot()
