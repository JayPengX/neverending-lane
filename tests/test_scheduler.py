"""Job priorities and the broadcast buffer."""

from engine.scheduler.jobs import JobKind, JobQueue, SceneBuffer


def test_priority_order():
    q = JobQueue()
    q.push(JobKind.MAINTAIN, "reflect:mei")
    q.push(JobKind.CATCH_UP, "catch:tom")
    q.push(JobKind.PRODUCE, "scene")
    q.push(JobKind.VOICE, "tts:1")
    assert [q.pop(buffer_full=True).kind for _ in range(4)] == [
        JobKind.PRODUCE, JobKind.VOICE, JobKind.CATCH_UP, JobKind.MAINTAIN]


def test_maintenance_waits_for_full_buffer():
    q = JobQueue()
    q.push(JobKind.MAINTAIN, "reflect:mei")
    assert q.pop(buffer_full=False) is None
    assert len(q) == 1
    assert q.pop(buffer_full=True).name == "reflect:mei"


def test_duplicate_jobs_ignored():
    q = JobQueue()
    assert q.push(JobKind.MAINTAIN, "a")
    assert not q.push(JobKind.MAINTAIN, "a")


def test_buffer_targets_and_urgency():
    b = SceneBuffer(min_scenes=3, min_seconds=300)
    assert b.needs_more() and b.urgency() == "normal"
    for _ in range(3):
        b.push({"duration_s": 120})
    assert b.full() and b.urgency() == "background"
    b.pop()
    assert b.needs_more()
