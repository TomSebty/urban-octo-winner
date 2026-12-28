"""Database table models (SQLModel, `table=True`).

Import every model module here, e.g. `from app.models.user import User`,
so the table is registered on SQLModel.metadata and Alembic's
`--autogenerate` can see it.
"""

from app.models.approval_decision import ApprovalDecision, Decision
from app.models.banned_word import BannedWord
from app.models.brand import Brand
from app.models.brand_membership import UserBrandMembership
from app.models.content_post import ContentPost, PostFormat, PostStatus
from app.models.past_post import PastPost
from app.models.post_embedding import PostEmbedding
from app.models.user import User

__all__ = [
    "ApprovalDecision",
    "BannedWord",
    "Brand",
    "ContentPost",
    "Decision",
    "PastPost",
    "PostEmbedding",
    "PostFormat",
    "PostStatus",
    "User",
    "UserBrandMembership",
]
