"""Length check for scripts written without spaces between words."""
import pytest

from src.hydration import DEFAULT_PARTIAL_WORD_THRESHOLD, _count_words


@pytest.mark.parametrize("sentence", ["俄罗斯和乌克兰星期五分别通报称停火协议遭到了破坏。",
                                      "ロシアとウクライナは停戦違反があったと発表した。"])
def test_cjk_article_passes_threshold(sentence):
    text = "\n".join([sentence] * 20)
    assert len(text.split()) < DEFAULT_PARTIAL_WORD_THRESHOLD
    assert _count_words(text) == len("".join(text.split())) // 2
    assert _count_words(text) >= DEFAULT_PARTIAL_WORD_THRESHOLD


def test_short_cjk_teaser_stays_below_threshold():
    assert _count_words("俄乌停火结束，基辅即遭空袭。") < DEFAULT_PARTIAL_WORD_THRESHOLD


@pytest.mark.parametrize("text", [
    "The truce began on Wednesday night.",
    "Перемирие началось в среду вечером.",
    "휴전은 수요일 밤에 시작되었다.",                      # Korean uses spaces
    "Xi Jinping (习近平) met the delegation in Beijing.",   # a few CJK characters
])
def test_other_languages_keep_whitespace_count(text):
    assert _count_words(text) == len(text.split())


def test_empty():
    assert _count_words("") == 0 and _count_words(None) == 0
