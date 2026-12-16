"""Prompt templates are voiced by the TTS and retold by the learner afterwards, so wording the
engine renders inaudibly is a content defect rather than a voice setting."""

import re

from app.db.seed import SCENARIOS

# This shape is voiced as one ~120 ms beat: a pronoun clitic right after an opening subordinator
# loses its vowels and runs into the next word, while the same clitic at the start of a sentence
# reads about twice as long. "Since it's ..." survives because "it" carries the reference.
SWALLOWED = re.compile(
    r"^(?:since|given that|now that|as|because|while|when|if|before|after)\s+"
    r"(?:i'm|i've|we're|we've|you're|you've|they're|they've)\b",
    re.I,
)


def test_no_template_hides_a_pronoun_clitic_behind_a_subordinator():
    offenders = [
        f"{scenario['slug']}: {prompt['template']}"
        for scenario in SCENARIOS
        for prompt in scenario["prompts"]
        if SWALLOWED.search(prompt["template"])
    ]
    assert not offenders, offenders
