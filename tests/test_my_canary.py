from lab.canary import StickyRouter


def test_ramp_only_affects_new_sessions():
    router = StickyRouter()
    sid = next(str(i) for i in range(1000) if 5 <= router.bucket(str(i)) < 25)
    router.set_percent(5)
    assert router.assign(sid) == "stable"
    for percent in (25, 50):
        router.set_percent(percent)
        assert router.assign(sid) == "stable"
    router.end_session(sid)
    assert router.assign(sid) == "canary"


def test_abort_drains_only_open_canaries():
    router = StickyRouter()
    assert router.assign("old") == "stable"
    router.set_percent(100)
    for sid in ("z", "a", "closed"):
        assert router.assign(sid) == "canary"
    router.end_session("closed")
    assert router.abort() == ["a", "z"]
    assert router.canary_percent == 0
    assert router.assign("z") == "canary"
    router.set_percent(100)
    assert router.assign("new") == "stable"
    router.end_session("a")
    assert router.abort() == ["z"]
