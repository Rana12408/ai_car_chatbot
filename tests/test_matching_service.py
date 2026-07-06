import sys

sys.stdout.reconfigure(encoding="utf-8")

from app.database.connection import SessionLocal
from app.database.models import User, UserAlert
from app.services.matching_service import find_matches

TEST_TELEGRAM_ID = 999999999
TEST_TELEGRAM_ID_2 = 999999998


def run_scenario(db_session, title, telegram_id, alert_kwargs):
    print(f"=== {title} ===")

    test_user = User(telegram_id=telegram_id, username="test_matching_user")
    db_session.add(test_user)
    db_session.flush()

    test_alert = UserAlert(user_id=test_user.id, **alert_kwargs)
    db_session.add(test_alert)
    db_session.flush()

    try:
        matches = find_matches(test_alert, db_session)

        print(f"Eslesen ilan sayisi: {len(matches)}\n")
        for match in matches:
            listing = match["listing"]
            print(f"- {listing.title}")
            print(f"  Puan: {match['score']}")
            print(f"  Breakdown: {match['breakdown']}\n")

        return matches
    finally:
        db_session.query(UserAlert).filter(UserAlert.id == test_alert.id).delete()
        db_session.query(User).filter(User.id == test_user.id).delete()
        db_session.commit()


def main():
    db_session = SessionLocal()
    try:
        run_scenario(
            db_session,
            "Senaryo 1: BMW 216d (eslesme bekleniyor)",
            TEST_TELEGRAM_ID,
            {
                "brand": "BMW",
                "model": "216d",
                "price_max": 2200000,
                "km_max": 150000,
                "city": None,
            },
        )

        print()

        matches_2 = run_scenario(
            db_session,
            "Senaryo 2: Mercedes (eslesme beklenmiyor, marka hic tutmuyor)",
            TEST_TELEGRAM_ID_2,
            {
                "brand": "Mercedes",
                "model": None,
                "price_min": None,
                "price_max": None,
                "km_max": None,
                "city": None,
            },
        )

        assert len(matches_2) == 0, "Mercedes senaryosunda hicbir ilan 70+ almamali"
        print("Dogrulama basarili: marka uyusmadiginda hicbir ilan 70 puani gecemiyor.")

    finally:
        db_session.close()


if __name__ == "__main__":
    main()
