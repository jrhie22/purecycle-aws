"""Request/response shapes for the analyze endpoint."""

from dataclasses import dataclass


@dataclass
class AnalyzeRequest:
    user_id: str
    image_base64: str
    media_type: str = "image/webp"

    @classmethod
    def from_payload(cls, payload: dict) -> "AnalyzeRequest":
        image_b64 = payload.get("image_base64")
        if not image_b64:
            raise ValueError("image_base64 is required")
        return cls(
            user_id=str(payload.get("user_id") or "anonymous"),
            image_base64=image_b64,
            media_type=payload.get("media_type", "image/webp"),
        )
