import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints


class Page[T](BaseModel):
    items: list[T]
    total: int
    limit: int
    offset: int


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _collapse_ws(v: str) -> str:
    return re.sub(r"\s+", " ", v).strip()


# Single-line text: whitespace collapsed, length-limited.
def ShortText(max_length: int, min_length: int = 0):
    return Annotated[
        str,
        AfterValidator(_collapse_ws),
        StringConstraints(min_length=min_length, max_length=max_length),
    ]


def normalise_tags(values: list[str], *, max_items: int, max_len: int) -> list[str]:
    """Trim, collapse whitespace, drop empties and case-insensitive duplicates, keep order."""
    seen: set[str] = set()
    out: list[str] = []
    for raw in values:
        v = _collapse_ws(raw)
        if not v:
            continue
        if len(v) > max_len:
            raise ValueError(f"each item must be at most {max_len} characters")
        key = v.lower()
        if key not in seen:
            seen.add(key)
            out.append(v)
    if len(out) > max_items:
        raise ValueError(f"at most {max_items} items allowed")
    return out
