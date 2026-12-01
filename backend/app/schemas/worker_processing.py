from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator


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

    @model_validator(mode="after")
    def source_artifacts(self, info: ValidationInfo):
        if info.context is not None:
            source_key = info.context.get("source_key")
            if not source_key:
                raise ValueError("Source film key is required")
            stem = source_key.rsplit(".", 1)[0]
            if self.proxy_key != f"{stem}.proxy-720p.mp4" or self.thumbnail_key != f"{stem}.thumb.jpg":
                raise ValueError("Proxy artifacts do not match source film")
        return self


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

    @model_validator(mode="after")
    def source_artifact(self, info: ValidationInfo):
        if info.context is not None:
            source_key = info.context.get("source_key")
            if not source_key:
                raise ValueError("Source film key is required")
            stem = source_key.rsplit(".", 1)[0]
            if self.tracks_key != f"{stem}.tracks-{self.model}.json.gz":
                raise ValueError("Detection artifact does not match source film and model")
        return self
