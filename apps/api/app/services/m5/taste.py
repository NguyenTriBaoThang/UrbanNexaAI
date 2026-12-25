"""What visitor stories say about when to go."""

from __future__ import annotations

# Hours of the day; 24 means midnight. Suggestions only: never shown as opening hours.
_ROLE_WINDOWS: dict[str, tuple[float, float]] = {
    "an_sang": (6, 10), "an_trua": (10.5, 14), "an_toi": (17, 21.5), "an_vat": (14, 21),
    "ca_phe": (7, 22), "nhau": (16, 23.5), "bar": (18, 24), "nhac": (18, 24), "karaoke": (14, 24),
    "cong_vien": (6, 20), "tam_linh": (7, 17), "the_thao": (6, 21),
    **dict.fromkeys(["mua_sam", "cho"], (9, 20)),
    **dict.fromkeys(["bao_tang", "trien_lam", "tham_quan"], (8, 17)),
    **dict.fromkeys(["vui_choi", "rap_phim", "thu_gian"], (9, 21)),
}
# A "khung" label opens more hours only when a visitor actually went then ("ke").
_LABEL_WINDOWS = {"khung:sang": (7, 11), "khung:chieu": (13, 17), "khung:toi": (18, 21.5), "khung:dem": (21, 24)}
_ANY_TIME = (8, 21)


def suggested_windows(roles: list[str], labels: dict[str, str]) -> list[tuple[float, float]]:
    """Merged hour windows to visit a place whose opening hours are unknown."""
    windows = [_ROLE_WINDOWS[role] for role in roles if role in _ROLE_WINDOWS]
    windows += [window for label, window in _LABEL_WINDOWS.items() if labels.get(label) == "ke"]
    merged: list[tuple[float, float]] = []
    for start, end in sorted(windows or [_ANY_TIME]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged
