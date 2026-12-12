"""Test B1 của riêng em: router canary phải giữ nguyên cohort theo session (slide §3)."""

from lab.canary import StickyRouter

SESSIONS = [f"TICKET-{i:04d}" for i in range(400)]


def test_ramp_does_not_move_open_sessions():
    """Tăng 5% -> 25% -> 50% rồi hạ về 0%: session đã mở KHÔNG được đổi cohort.

    Nếu assign() bốc thăm lại theo tỉ lệ hiện tại ở mỗi lượt, các session có bucket trong [5, 50) sẽ đổi
    stable -> canary khi tăng tỉ lệ, và mọi session canary sẽ đổi về stable khi hạ về 0 -> test này fail.
    """
    r = StickyRouter()
    r.set_percent(5)
    first = {s: r.assign(s) for s in SESSIONS}
    assert 0 < sum(c == "canary" for c in first.values()) < len(SESSIONS) * 0.15
    for pct in (25, 50, 0):
        r.set_percent(pct)
        for turn in range(3):
            assert {s: r.assign(s) for s in SESSIONS} == first, f"đổi cohort ở {pct}% lượt {turn}"


def test_new_sessions_follow_current_percent():
    r = StickyRouter()
    r.set_percent(50)
    new = [f"NEW-{i}" for i in range(400)]
    cohorts = {s: r.assign(s) for s in new}
    for s, c in cohorts.items():
        assert c == ("canary" if r.bucket(s) < 50 else "stable")


def test_abort_drains_canary_and_routes_new_sessions_to_stable():
    r = StickyRouter()
    r.set_percent(25)
    cohorts = {s: r.assign(s) for s in SESSIONS}
    expected_drain = sorted(s for s, c in cohorts.items() if c == "canary")
    assert expected_drain, "cần có session canary để test abort"

    drained = r.abort()
    assert drained == expected_drain          # đủ, đúng và đã sắp xếp
    assert r.aborted and r.canary_percent == 0
    # Session đang mở giữ nguyên cohort cũ (drain có kiểm soát, không cắt ngang).
    assert all(r.assign(s) == cohorts[s] for s in SESSIONS)
    # Session mới luôn về stable, kể cả khi ai đó lỡ set lại tỉ lệ sau abort.
    r.set_percent(100)
    assert all(r.assign(f"AFTER-{i}") == "stable" for i in range(200))


def test_end_session_releases_assignment():
    r = StickyRouter()
    r.set_percent(100)
    assert r.assign("T1") == "canary"
    r.end_session("T1")
    assert "T1" not in r.assignments
    r.set_percent(0)
    assert r.assign("T1") == "stable"        # ticket mở lại = session mới -> theo tỉ lệ hiện tại
