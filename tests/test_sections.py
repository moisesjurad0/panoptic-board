"""The sections around the loop: typed blockers, the outbox, progress, briefs, agents, health and chats."""
import pytest

from panoptic_board import model
from panoptic_board.model import BoardError

TODAY = "2026-03-02"
NOW = "2026-03-02 10:00"
LATER = "2026-03-02 11:00"


@pytest.fixture
def board():
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", TODAY, recommendation="Yes.")
    model.add_row(b, "action", "ROTATE-KEY", "ORBIT-API", "Rotate the key.", TODAY)
    model.set_card(b, "ORBIT-API", "wip", NOW, title="Orbit API")
    return b


# ------------------------------------------------------------------ cards: icon, priority, typed blockers
def test_a_new_board_has_every_section(board):
    for section in ("outbox", "progress", "briefs", "agents", "health", "chats", "inventory"):
        assert model.new_board("x")[section] == []


def test_card_set_keeps_icon_and_priority(board):
    card = model.set_card(board, "ORBIT-API", "wip", NOW, icon="🛰️", priority="high")
    assert card["icon"] == "🛰️" and card["priority"] == "high"


def test_card_set_rejects_an_unknown_priority(board):
    with pytest.raises(BoardError, match="priority"):
        model.set_card(board, "ORBIT-API", "wip", NOW, priority="urgent")


@pytest.mark.parametrize("kind", ["person", "tool", "dev", "card"])
def test_a_stopped_card_says_what_holds_it(board, kind):
    card = model.set_card(board, "ORBIT-API", "blocked", NOW, blocker={"kind": kind, "by": "the vendor"})
    assert card["blocker"] == {"kind": kind, "by": "the vendor"}
    assert card["status_since"] == NOW


def test_a_blocker_needs_a_known_kind(board):
    with pytest.raises(BoardError, match="blocker"):
        model.set_card(board, "ORBIT-API", "blocked", NOW, blocker={"kind": "weather", "by": "rain"})


def test_a_blocker_only_fits_a_stopped_card(board):
    with pytest.raises(BoardError, match="stopped"):
        model.set_card(board, "ORBIT-API", "wip", NOW, blocker={"kind": "person", "by": "Ada"})


def test_leaving_stopped_drops_the_blocker_and_restarts_the_clock(board):
    model.set_card(board, "ORBIT-API", "waiting", NOW, blocker={"kind": "person", "by": "Ada"})
    card = model.set_card(board, "ORBIT-API", "wip", LATER)
    assert "blocker" not in card and card["status_since"] == LATER


def test_the_same_status_keeps_its_clock(board):
    model.set_card(board, "ORBIT-API", "waiting", NOW)
    assert model.set_card(board, "ORBIT-API", "waiting", LATER, note="Still.")["status_since"] == NOW


# ------------------------------------------------------------------ sub-classes of each column
def test_a_wip_card_with_an_open_row_waits_on_you(board):
    assert model.subclass(board, model.find_card(board, "ORBIT-API")) == "yours"


def test_a_wip_card_whose_rows_all_run_is_under_way(board):
    model.go(board, "DB-INDEX", NOW)
    model.close(board, "ROTATE-KEY", "Rotated.", NOW)
    assert model.subclass(board, model.find_card(board, "ORBIT-API")) == "running"


def test_a_stopped_card_is_classed_by_its_blocker(board):
    card = model.set_card(board, "ORBIT-API", "blocked", NOW, blocker={"kind": "tool", "by": "CI quota"})
    assert model.subclass(board, card) == "tool"
    assert model.subclass(board, model.set_card(board, "ORBIT-WEB", "waiting", NOW, title="Web")) == "unknown"
    assert model.subclass(board, model.set_card(board, "ORBIT-DOCS", "deferred", NOW, title="Docs")) == "deferred"


def test_done_and_todo_cards_are_classed_by_their_status(board):
    assert model.subclass(board, model.set_card(board, "A", "done", NOW, title="A")) == "done"
    assert model.subclass(board, model.set_card(board, "B", "dropped", NOW, title="B")) == "dropped"
    assert model.subclass(board, model.set_card(board, "C", "todo", NOW, title="C")) == "todo"


def test_the_score_puts_what_waits_on_you_first(board):
    model.set_card(board, "ORBIT-WEB", "wip", NOW, title="Web")
    model.set_card(board, "ORBIT-OLD", "done", NOW, title="Old")
    score = lambda cid: model.card_score(board, model.find_card(board, cid))
    assert score("ORBIT-API") > score("ORBIT-WEB") > score("ORBIT-OLD") == 0
    model.set_card(board, "ORBIT-WEB", "wip", NOW, priority="high")
    assert score("ORBIT-WEB") == 3


# ------------------------------------------------------------------ stars (bookmarks)
def test_a_message_can_be_starred_and_unstarred(board):
    board["inbox"].append({"id": "IN-1", "from": "scout", "date": TODAY, "text": "Done."})
    model.star(board, "inbox", "IN-1", True)
    assert board["inbox"][0]["star"] is True
    model.star(board, "inbox", "IN-1", False)
    assert "star" not in board["inbox"][0]


def test_starring_an_unknown_item_fails(board):
    with pytest.raises(BoardError, match="IN-9"):
        model.star(board, "inbox", "IN-9", True)


# ------------------------------------------------------------------ outbox: drafts the human sends by hand
def test_an_outbox_message_starts_as_a_draft(board):
    msg = model.add_outbox(board, "OUT-VENDOR", "Vendor support", "Please raise our limit.", NOW, channel="email")
    assert msg["status"] == "draft" and msg["to"] == "Vendor support" and msg["channel"] == "email"


def test_an_outbox_status_must_be_known(board):
    model.add_outbox(board, "OUT-VENDOR", "Vendor", "Hi.", NOW)
    with pytest.raises(BoardError, match="outbox status"):
        model.set_outbox(board, "OUT-VENDOR", "lost", NOW)
    assert model.set_outbox(board, "OUT-VENDOR", "sent", LATER)["status_at"] == LATER


def test_outbox_ids_share_the_row_namespace(board):
    with pytest.raises(BoardError, match="already exists"):
        model.add_outbox(board, "DB-INDEX", "Vendor", "Hi.", NOW)


# ------------------------------------------------------------------ progress: fronts and their stages
def test_a_front_collects_stages_in_order(board):
    model.add_front(board, "RELEASE", "Spring release", NOW, card="ORBIT-API")
    model.set_stage(board, "RELEASE", "done", NOW, text="Freeze the branch")
    model.set_stage(board, "RELEASE", "yours", NOW, text="Sign the build", owner="you")
    front = model.find_in(board, "progress", "RELEASE")
    assert [s["text"] for s in front["stages"]] == ["Freeze the branch", "Sign the build"]
    assert model.front_done(front) == (1, 2)


def test_a_stage_changes_by_its_number(board):
    model.add_front(board, "RELEASE", "Spring release", NOW)
    model.set_stage(board, "RELEASE", "todo", NOW, text="Freeze the branch")
    model.set_stage(board, "RELEASE", "done", LATER, n=1)
    stage = model.find_in(board, "progress", "RELEASE")["stages"][0]
    assert stage["status"] == "done" and stage["at"] == LATER and stage["text"] == "Freeze the branch"


def test_a_stage_needs_a_text_a_known_status_and_an_existing_number(board):
    model.add_front(board, "RELEASE", "Spring release", NOW)
    with pytest.raises(BoardError, match="text"):
        model.set_stage(board, "RELEASE", "todo", NOW)
    with pytest.raises(BoardError, match="stage status"):
        model.set_stage(board, "RELEASE", "maybe", NOW, text="x")
    with pytest.raises(BoardError, match="stage 3"):
        model.set_stage(board, "RELEASE", "done", NOW, n=3)


# ------------------------------------------------------------------ briefs: the long form of a decision
def test_a_brief_carries_the_problem_and_the_recommendation(board):
    brief = model.add_brief(board, "BRIEF-CDN", "Which CDN?", "high", "Tiles are 8 min late.", "Keep the CDN, lower the TTL.",
                            TODAY, options=["Keep", "Switch"])
    assert brief["urgency"] == "high" and brief["options"] == ["Keep", "Switch"] and brief["opened"] == TODAY


def test_a_brief_needs_a_problem_a_recommendation_and_a_known_urgency(board):
    with pytest.raises(BoardError, match="problem"):
        model.add_brief(board, "BRIEF-CDN", "Which CDN?", "high", "", "Keep.", TODAY)
    with pytest.raises(BoardError, match="recommendation"):
        model.add_brief(board, "BRIEF-CDN", "Which CDN?", "high", "Late tiles.", " ", TODAY)
    with pytest.raises(BoardError, match="urgency"):
        model.add_brief(board, "BRIEF-CDN", "Which CDN?", "now", "Late tiles.", "Keep.", TODAY)


def test_a_brief_closes_once(board):
    model.add_brief(board, "BRIEF-CDN", "Which CDN?", "low", "Late tiles.", "Keep.", TODAY)
    model.close_brief(board, "BRIEF-CDN", "Kept; TTL lowered.", NOW)
    assert model.find_in(board, "briefs", "BRIEF-CDN")["closed"] == {"at": NOW, "text": "Kept; TTL lowered."}
    with pytest.raises(BoardError, match="already closed"):
        model.close_brief(board, "BRIEF-CDN", "again", NOW)


# ------------------------------------------------------------------ agents: who is working right now
def test_an_agent_is_created_then_updated(board):
    model.set_agent(board, "a1", NOW, title="Build the index", state="working", row="DB-INDEX", model="large-1",
                    steps_done=1, steps_total=4, last_step="Measured the query")
    agent = model.set_agent(board, "a1", LATER, state="waiting", steps_done=2)
    assert agent["started"] == NOW and agent["signal"] == LATER
    assert (agent["state"], agent["steps_done"], agent["steps_total"], agent["row"]) == ("waiting", 2, 4, "DB-INDEX")


def test_a_new_agent_needs_a_title_and_a_known_state(board):
    with pytest.raises(BoardError, match="title"):
        model.set_agent(board, "a1", NOW, state="working")
    with pytest.raises(BoardError, match="agent state"):
        model.set_agent(board, "a1", NOW, title="x", state="dancing")


def test_dropping_an_agent_removes_it(board):
    model.set_agent(board, "a1", NOW, title="x", state="idle")
    model.drop(board, "agents", "a1")
    assert board["agents"] == []
    with pytest.raises(BoardError, match="a1"):
        model.drop(board, "agents", "a1")


# ------------------------------------------------------------------ health: what the checkers found
def test_a_finding_keeps_the_day_it_was_first_seen(board):
    model.set_health(board, "BACKUP-STALE", "high", "Backup older than 48 h", NOW, source="heartbeats", command="tail backup.log")
    finding = model.set_health(board, "BACKUP-STALE", "medium", "Backup older than 48 h", LATER, known=True)
    assert finding["since"] == NOW and finding["severity"] == "medium" and finding["known"] is True
    assert finding["command"] == "tail backup.log"


def test_a_finding_needs_a_known_severity(board):
    with pytest.raises(BoardError, match="severity"):
        model.set_health(board, "X", "fatal", "x", NOW)


# ------------------------------------------------------------------ chats: what was said, by day
def test_chat_messages_get_running_ids(board):
    first = model.add_chat(board, "you", "Ship it on Friday.", NOW)
    second = model.add_chat(board, "agent", "Noted: Friday.", LATER)
    assert (first["id"], second["id"]) == ("C-1", "C-2") and second["at"] == LATER


def test_a_chat_needs_a_speaker_and_a_text(board):
    with pytest.raises(BoardError, match="who"):
        model.add_chat(board, "bot", "hi", NOW)
    with pytest.raises(BoardError, match="text"):
        model.add_chat(board, "you", "  ", NOW)


# ------------------------------------------------------------------ validation and counts
def test_validate_rejects_unknown_values_in_the_new_sections(board):
    board["outbox"].append({"id": "OUT-1", "to": "x", "text": "x", "status": "lost"})
    with pytest.raises(BoardError, match="outbox status"):
        model.validate(board)


def test_validate_accepts_a_board_from_before_the_new_sections():
    old = {"title": "Old", "version": 3, "stamp": "", "decisions": [], "actions": [], "inbox": [], "docs": [], "cards": []}
    model.validate(old)
    assert model.counts(old) == {"outbox": 0, "briefs": 0, "agents": 0, "health": 0, "yours": 0, "stars": 0}


def test_counts_measure_the_badges(board):
    model.add_outbox(board, "OUT-1", "Vendor", "Hi.", NOW)
    model.add_brief(board, "BRIEF-1", "Q?", "low", "P.", "R.", TODAY)
    model.set_agent(board, "a1", NOW, title="x", state="working")
    model.set_agent(board, "a2", NOW, title="y", state="closed")
    model.set_health(board, "H1", "high", "x", NOW)
    model.set_health(board, "H2", "high", "y", NOW, known=True)
    model.add_front(board, "F", "Front", NOW)
    model.set_stage(board, "F", "yours", NOW, text="Sign")
    board["inbox"].append({"id": "IN-1", "from": "scout", "date": TODAY, "text": "Done.", "star": True})
    assert model.counts(board) == {"outbox": 1, "briefs": 1, "agents": 1, "health": 1, "yours": 1, "stars": 1}
