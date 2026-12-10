"""The prompt recorder, over the committed week fixture: offline, at its frozen clock."""

from record_prompt_goldens import ANSWER, record


def test_judges_the_week_once_and_keeps_the_answer_for_an_unchanged_prompt():
    cases = {case["name"]: case for case in record()["cases"]}

    assert [sent["kind"] for sent in cases["judgment.judge"]["sent"]] == ["structured"]
    assert cases["judgment.again"]["sent"] == []
    assert cases["judgment.latest"]["body"]["answer"]["strategy"] == ANSWER["strategy"]


def test_resends_the_conversation_each_turn_and_keeps_a_question_that_failed_out_of_it():
    cases = record()["cases"]
    replies = [sent for case in cases for sent in case["sent"] if sent["kind"] == "reply"]
    gone = next(case for case in cases if case["status"] == 409)

    assert [sent["history"] for sent in replies] == list(range(0, 2 * len(replies), 2))
    assert gone["body"]["code"] == "subject_gone"
    assert gone["sent"] == []
