from crag.ask import wrap


def test_wrap_keeps_bullet_points_on_their_own_lines():
    text = "- first point [1]\n- second point [2]"
    assert wrap(text) == text


def test_wrap_breaks_long_lines():
    wrapped = wrap("word " * 60, width=100)
    assert max(len(line) for line in wrapped.splitlines()) <= 100
