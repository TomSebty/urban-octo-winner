"""Demo data for the presentation (#120): an owner, a creator, a brand and sample posts.

Run from the backend folder, after `alembic upgrade head`:

    .venv\\Scripts\\python.exe -m scripts.seed_demo

Safe to run again: it only adds what is missing. The demo logins are listed in .env.example.
"""

from sqlmodel import Session, select

from app.core.security import hash_password
from app.db.session import engine
from app.models import BannedWord, Brand, ContentPost, PostStatus, User, UserBrandMembership
from app.schemas.auth import Role

PASSWORD = "demo-pass-123"
OWNER_EMAIL = "owner@demo.brandvoice"
CREATOR_EMAIL = "creator@demo.brandvoice"
BRAND_NAME = "המאפייה של דנה"

POSTS = [
    (
        PostStatus.APPROVED,
        {
            "hook": "יש ריח של חלה טרייה בשכונה 🍞",
            "body": "כל יום שישי מ־7 בבוקר החלות יוצאות מהתנור, עדיין חמות.\nבואו מוקדם, הן נגמרות עד הצהריים.",
            "cta": "שמרו לכם חלה בהודעה אלינו",
        },
    ),
    (
        PostStatus.PENDING,
        {
            "hook": "עוגת השמרים של סבתא חזרה!",
            "body": "אחרי שביקשתם, היא שוב על המדף: שוקולד, קינמון ומלא אהבה.",
            "cta": "בואו לטעום עד סוף השבוע",
        },
    ),
    (
        PostStatus.DRAFT,
        {
            "hook": "מה אופים לכם השבוע?",
            "body": "אנחנו מתלבטים בין מאפה גבינה לבין רוגלך פיסטוק. מה אתם הייתם בוחרים?",
            "cta": "כתבו לנו בתגובות",
        },
    ),
]


def get_or_create_user(session: Session, email: str, role: Role) -> User:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        user = User(email=email, hashed_password=hash_password(PASSWORD), role=role)
        session.add(user)
        session.commit()
        session.refresh(user)
    return user


def seed(session: Session) -> Brand:
    owner = get_or_create_user(session, OWNER_EMAIL, Role.OWNER)
    creator = get_or_create_user(session, CREATOR_EMAIL, Role.CREATOR)

    brand = session.exec(select(Brand).where(Brand.owner_user_id == owner.id, Brand.name == BRAND_NAME)).first()
    if brand is None:
        brand = Brand(
            name=BRAND_NAME,
            owner_user_id=owner.id,
            business_type="מאפייה שכונתית",
            tone="חם, משפחתי, עם הומור קליל",
            audience="משפחות צעירות בשכונה",
        )
        session.add(brand)
        session.commit()
        session.refresh(brand)
        session.add_all(BannedWord(brand_id=brand.id, word=w) for w in ["זול", "מבצע"])

    member = session.exec(
        select(UserBrandMembership).where(
            UserBrandMembership.user_id == creator.id, UserBrandMembership.brand_id == brand.id
        )
    ).first()
    if member is None:
        session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))

    if session.exec(select(ContentPost).where(ContentPost.brand_id == brand.id)).first() is None:
        session.add_all(
            ContentPost(brand_id=brand.id, author_id=creator.id, title=body["hook"], status=status, body_json=body)
            for status, body in POSTS
        )
    session.commit()
    return brand


if __name__ == "__main__":
    with Session(engine) as session:
        brand = seed(session)
        print(f"Demo ready: brand {brand.id}. Log in as {OWNER_EMAIL} or {CREATOR_EMAIL}, password {PASSWORD}")
