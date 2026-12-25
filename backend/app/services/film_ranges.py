MAX_FILM_SECOND = 2 ** 31 - 1


def valid_optional_film_range(start: int | None, end: int | None) -> bool:
    return (
        all(value is None or (type(value) is int and 0 <= value <= MAX_FILM_SECOND) for value in (start, end))
        and (start is None or end is None or start < end)
    )


def valid_film_range(start: int | None, end: int | None, duration: int | None = None) -> bool:
    return (
        type(start) is int
        and type(end) is int
        and 0 <= start < end <= MAX_FILM_SECOND
        and (duration is None or end <= duration)
    )
