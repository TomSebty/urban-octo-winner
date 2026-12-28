"""Output shapes for the non-text formats (#66). Text is TextPostOutput in text_post.py."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.text_post import TextPostOutput


class _Strict(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class Slide(_Strict):
    headline: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=400)


class CarouselPostOutput(_Strict):
    hook: str = Field(min_length=1, max_length=200, description="Cover slide line that stops the scroll")
    slides: list[Slide] = Field(min_length=2, max_length=10, description="The swipeable slides")
    cta: str = Field(min_length=1, max_length=200, description="Call to action on the last slide")


class ImagePostOutput(_Strict):
    image_prompt: str = Field(min_length=1, max_length=1000, description="What the image should show")
    caption: str = Field(min_length=1, max_length=2200)
    cta: str = Field(default="", max_length=200)


class ReelPostOutput(_Strict):
    hook: str = Field(min_length=1, max_length=200, description="First 3 seconds, spoken or on screen")
    scenes: list[str] = Field(min_length=2, max_length=10, description="Shot-by-shot script")
    caption: str = Field(min_length=1, max_length=2200)
    cta: str = Field(default="", max_length=200)


OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "text": TextPostOutput,
    "carousel": CarouselPostOutput,
    "image": ImagePostOutput,
    "reel": ReelPostOutput,
}


def post_title(post: dict) -> str:
    """A short title for the post list: the hook, or the caption for an image post."""
    return (post.get("hook") or post.get("caption") or "Untitled")[:200]
