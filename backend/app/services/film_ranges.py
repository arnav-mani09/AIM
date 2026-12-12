MAX_FILM_SECOND = 2 ** 31 - 1


def valid_film_range(start: int | None, end: int | None, duration: int | None = None) -> bool:
    return (
        type(start) is int
        and type(end) is int
        and 0 <= start < end <= MAX_FILM_SECOND
        and (duration is None or end <= duration)
    )
