"""An answer from the page: it is queued once, delivered once, and never goes back."""
import pytest

from panoptic_board.domain.outbox.answer import Answer, AlreadyDelivered, InvalidAnswer, fold

NOW, LATER = "2026-03-02 10:00", "2026-03-02 10:05"


def queued(**over):
    args = dict(msg_id="m-12345678", row="DB-INDEX", text=" go ", now=NOW)
    return Answer.queue(**{**args, **over})


def test_a_queued_answer_keeps_what_was_said_trimmed():
    a = queued()
    assert (a.msg_id, a.row, a.text, a.state, a.received) == ("m-12345678", "DB-INDEX", "go", "queued", NOW)


@pytest.mark.parametrize("over", [{"msg_id": "short"}, {"msg_id": "has space 123"}, {"row": "db index"}, {"row": ""},
                                  {"text": "   "}, {"text": "x" * 4001}, {"text": 5}])
def test_an_answer_that_cannot_be_taken_is_refused(over):
    with pytest.raises(InvalidAnswer):
        queued(**over)


def test_the_longest_text_is_still_taken():
    assert len(queued(text="x" * 4000).text) == 4000


def test_delivery_moves_forward_once_and_keeps_who_and_when():
    a = queued().deliver("agent-1", LATER)
    assert (a.state, a.delivered, a.by) == ("delivered", LATER, "agent-1")
    with pytest.raises(AlreadyDelivered):
        a.deliver("agent-2", LATER)


def test_an_answer_is_a_value_it_is_never_changed_in_place():
    a = queued()
    a.deliver("x", LATER)
    assert a.state == "queued"


def test_folding_the_events_gives_the_states_in_arrival_order_and_the_first_word_stands():
    events = [
        {"ev": "queued", "msg_id": "m-aaaaaaaa", "row": "A-1", "text": "one", "at": NOW},
        {"ev": "queued", "msg_id": "m-bbbbbbbb", "row": "B-1", "text": "two", "at": NOW},
        {"ev": "queued", "msg_id": "m-aaaaaaaa", "row": "A-1", "text": "again", "at": LATER},       # a repeat adds nothing
        {"ev": "delivered", "msg_id": "m-aaaaaaaa", "by": "first", "at": LATER},
        {"ev": "delivered", "msg_id": "m-aaaaaaaa", "by": "second", "at": LATER},                     # the first delivery stands
        {"ev": "delivered", "msg_id": "m-zzzzzzzz", "by": "ghost", "at": LATER},                      # of an answer never queued
        {"ev": "other", "msg_id": "m-bbbbbbbb"},
    ]
    states = fold(events)
    assert list(states) == ["m-aaaaaaaa", "m-bbbbbbbb"]
    assert states["m-aaaaaaaa"].text == "one" and states["m-aaaaaaaa"].by == "first" and states["m-bbbbbbbb"].state == "queued"
