from bench.prompts import extract_answer
from bench.score import official, strict


def test_official_matches_upstream_rule():
    assert official("Sam Bankman-Fried", "Sam Bankman-Fried")
    assert official("The answer is no idea", "No")  # lenient: shares "no"
    assert not official("Yes", "no")


def test_strict_is_exact_after_normalizing():
    assert strict("Yes.", "Yes")
    assert strict("the Google", "Google")
    assert not strict("Yes, Google", "Google")
    assert strict("Insufficient information", "Insufficient information.")


def test_extract_answer_takes_last_answer_line():
    reply = "Fortune says X.\nTechCrunch says X.\nAnswer: Sam Bankman-Fried"
    assert extract_answer(reply) == "Sam Bankman-Fried"
    assert extract_answer('Answer: "No"') == "No"
    assert extract_answer("No answer line") == "No answer line"
