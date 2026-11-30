from pydantic import BaseModel, Field, field_validator


class ProxyWorkerResult(BaseModel):
    proxy_key: str = Field(strict=True, min_length=1)
    thumbnail_key: str = Field(strict=True, min_length=1)
    duration_seconds: float = Field(strict=True, gt=0, le=2 ** 31 - 1, allow_inf_nan=False)

    @field_validator("proxy_key", "thumbnail_key")
    @classmethod
    def nonblank_keys(cls, value):
        if not value.strip():
            raise ValueError("Output keys cannot be blank")
        return value


class DetectionWorkerResult(BaseModel):
    tracks_key: str = Field(strict=True, min_length=1)
    model: str = Field(strict=True, min_length=1)
    frames: int = Field(strict=True, gt=0)
    tracks: int = Field(strict=True, ge=0)

    @field_validator("tracks_key", "model")
    @classmethod
    def nonblank_metadata(cls, value):
        if not value.strip():
            raise ValueError("Detection output metadata cannot be blank")
        return value
