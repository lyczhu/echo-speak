from app.domain.drill import can_be_repeat_target, echoes_prompt, retell_ok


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


def test_reading_the_question_back_is_an_echo():
    question = "How has your weekend been so far?"
    assert echoes_prompt("How has your weekend been so far.", question)
    assert echoes_prompt("how has your weekend been so far", question)


def test_a_real_answer_is_not_an_echo():
    question = "How has your weekend been so far?"
    assert not echoes_prompt("It was quiet. I stayed home and read a book.", question)
    # Partial reuse of the question is normal when answering it.
    assert not echoes_prompt("My weekend was short, I worked on Saturday.", question)


def test_answering_an_introduction_is_not_an_echo():
    # The scene prompt is a statement here, so an answer naturally reuses its opening words; the
    # words it adds are what keeps it from being read back.
    prompt = "Hi, I don't think we've met. I'm Tom's colleague."
    assert not echoes_prompt("Hi, I'm your new neighbor. I work upstairs.", prompt)


def test_a_prompt_without_content_words_cannot_be_echoed():
    assert not echoes_prompt("anything", "How are you?")


def test_full_coverage_requires_every_content_word():
    reference = "Sorry, I have a difficult bug."
    # Verbatim contexts (review / read-aloud / retake) must not pass a meaning-changing word.
    assert not retell_ok("Sorry, I have a difficult bar.", reference, min_coverage=1.0)
    assert retell_ok("Sorry, I have a difficult bug.", reference, min_coverage=1.0)
    # Inflection is still ignored at full coverage: worked / work stem alike.
    assert retell_ok("I work on the login page.", "I worked on the login page.", min_coverage=1.0)
