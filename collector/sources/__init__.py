import functools

TABLE_SIZE = 100


class ParseError(Exception):
    """응답 형식이 예상과 다를 때."""


def wrap_errors(fn):
    """어떤 형식 오류든 ParseError 하나로 통일한다."""
    @functools.wraps(fn)
    def inner(*a, **kw):
        try:
            return fn(*a, **kw)
        except ParseError:
            raise
        except (KeyError, TypeError, ValueError, IndexError, AttributeError) as e:
            raise ParseError(f"{fn.__name__}: {type(e).__name__}: {e}") from e
    return inner


def check_table(entries: list, size: int = TABLE_SIZE) -> list:
    """순위표 검증: 정확히 size줄(기본 100), 순위는 1~size 정수이며 겹치지 않는다."""
    if len(entries) != size:
        raise ParseError(f"행 수 {len(entries)} != {size}")
    ranks = [e["rank"] for e in entries]
    if (any(not isinstance(r, int) or isinstance(r, bool) or not 1 <= r <= size for r in ranks)
            or len(set(ranks)) != size):
        raise ParseError(f"순위가 1~{size} 범위의 서로 다른 정수가 아님")
    return entries
