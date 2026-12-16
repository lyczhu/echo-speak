from app.domain.drill import can_be_repeat_target


def test_fragment_is_not_a_repeat_target():
    assert not can_be_repeat_target("I did")
    assert not can_be_repeat_target("already finished")
    assert not can_be_repeat_target("say that again")


def test_sentence_made_of_function_words_is_not_a_target():
    # Long enough to look like a sentence, yet retell_ok could never judge it: every word is a
    # stopword, so the content-word set comes out empty.
    assert not can_be_repeat_target("I will do it again")


def test_full_sentence_with_content_words_is_a_target():
    assert can_be_repeat_target("Yesterday I did the login page.")
    assert can_be_repeat_target("I think it is fine.")
