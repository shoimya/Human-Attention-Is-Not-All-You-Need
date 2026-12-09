"""Tests for methods/binarysearchV2.py: binary search that leaves out step 0 when step 0 is the task.

Press play on this file to run all its tests. The model is replaced by scripted answers, so no server is needed
and nothing is written to runs/.
"""

import json
import sys
from pathlib import Path

# Here we add the project folder and the methods folder to Python's search path,
# so this file can import binarysearchV2.py and data.py when you press play on it.
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_FOLDER))
sys.path.insert(0, str(PROJECT_FOLDER / "methods"))

import pytest

import data
import settings
import binarysearchV2


def make_run(number_of_steps: int = 10, task_at_step_0: bool = True) -> data.Trajectory:
    """Build a made-up run with the given number of steps, whose Decisive step is 6.
    With task_at_step_0, step 0 is the human asking the task, as in every Who&When Hand-Crafted run."""
    question = "Made-up task?"
    steps = [data.Step(index=number, agent="WebSurfer", text=f"Made-up step {number}.") for number in range(number_of_steps)]
    if task_at_step_0:
        # Here step 0 holds the task, the way Hand-Crafted runs start.
        steps[0] = data.Step(index=0, agent="human", text=question)
    return data.Trajectory(file_name="made_up.json", id="made-up", question=question, steps=steps,
                           decisive_step=6, decisive_agent="WebSurfer", decisive_reason="made-up reason")


def fake_model(monkeypatch, halves: list[str | None]) -> list[dict]:
    """Replace the live model with scripted halves, used in order; None stands for a reply that is not valid JSON.
    Return every call's details, in order."""
    calls = []

    def answer_from_the_script(role, model, system_prompt, steps, question, answer_format, temperature, seed, log,
                               reply_limit):
        """Log the call the way send_to_ollama() does, then give the next scripted half."""
        calls.append({"role": role, "model": model, "system_prompt": system_prompt, "steps": steps,
                      "question": question, "answer_format": answer_format, "temperature": temperature,
                      "seed": seed, "reply_limit": reply_limit})
        log.append({"role": role, "model": model, "system_prompt": system_prompt, "reply": "made-up reply",
                    "thinking": "", "tokens_read": 100, "tokens_written": 5, "seconds": 1.0,
                    "temperature": temperature, "seed": seed, "context_window": 8192,
                    "prompt_may_be_cut": False, "reply_was_cut": False})
        half = halves.pop(0)
        # Here a None answer behaves like a broken reply: send_to_ollama() raises this error for it.
        if half is None:
            raise json.JSONDecodeError("not valid JSON", "made-up reply", 0)
        return {"half": half}

    # Here we swap the real model call for the script, only for this test; pytest puts the real one back afterwards.
    monkeypatch.setattr(binarysearchV2.runV2, "send_to_ollama", answer_from_the_script)
    return calls


def log_text_of(log_folder: Path) -> str:
    """Return the text of the one log a test wrote."""
    return next(log_folder.glob("run_0_*.md")).read_text()


# ---------- Where the search starts ----------
def test_step_0_is_left_out_when_it_is_the_task(monkeypatch, tmp_path):
    """When step 0 is the task, always choosing the upper half ends on step 1, not step 0."""
    calls = fake_model(monkeypatch, ["upper half"] * 4)

    answer = binarysearchV2.run_binary_search(make_run(10), run_number=0, log_folder=tmp_path)

    assert answer == 1
    assert "Review the following conversation segment from step 1 to step 9" in calls[0]["question"]
    assert "upper half (from step 1 to step 5)" in calls[0]["question"]
    assert "lower half (from step 6 to step 9)" in calls[0]["question"]


def test_step_0_stays_when_it_is_not_the_task(monkeypatch, tmp_path):
    """When step 0 is an agent's turn, as in the Algorithm-Generated runs, the search starts at step 0 as before."""
    calls = fake_model(monkeypatch, ["upper half"] * 4)

    answer = binarysearchV2.run_binary_search(make_run(10, task_at_step_0=False), run_number=0, log_folder=tmp_path)

    assert answer == 0
    assert "Review the following conversation segment from step 0 to step 9" in calls[0]["question"]


def test_the_task_is_still_in_the_prompt_but_not_in_the_segment(monkeypatch, tmp_path):
    """The model still reads the task on its own line, but step 0 is no longer one of the steps it chooses from."""
    calls = fake_model(monkeypatch, ["upper half"] * 4)

    binarysearchV2.run_binary_search(make_run(10), run_number=0, log_folder=tmp_path)

    first_question = calls[0]["question"]
    assert "The problem to address is as follows: Made-up task?" in first_question
    assert "human: Made-up task?" not in first_question
    assert "WebSurfer: Made-up step 1." in first_question


def test_a_run_of_only_the_task_and_one_step_needs_no_call(monkeypatch, tmp_path):
    """With step 0 left out, a two-step run has one step to choose from, so the answer is step 1 with no model call."""
    calls = fake_model(monkeypatch, [])

    answer = binarysearchV2.run_binary_search(make_run(2), run_number=0, log_folder=tmp_path)

    assert answer == 1
    assert calls == []


def test_a_run_of_only_the_task_keeps_step_0(monkeypatch, tmp_path):
    """A run whose only step is the task has nothing else to choose, so step 0 stays the answer."""
    calls = fake_model(monkeypatch, [])

    answer = binarysearchV2.run_binary_search(make_run(1), run_number=0, log_folder=tmp_path)

    assert answer == 0
    assert calls == []


def test_step_0_is_the_task_only_when_the_human_asks_the_whole_question():
    """Step 0 is the task only when the human wrote it and it holds the full question; an empty question never matches."""
    assert binarysearchV2.step_zero_is_the_task(make_run(10)) is True
    assert binarysearchV2.step_zero_is_the_task(make_run(10, task_at_step_0=False)) is False

    run_with_no_question = make_run(10)
    run_with_no_question.question = ""
    assert binarysearchV2.step_zero_is_the_task(run_with_no_question) is False


def test_an_agent_quoting_the_task_at_step_0_stays_in_the_search(monkeypatch, tmp_path):
    """In Algorithm-Generated runs the first agent often repeats the task in its turn, and that turn can be the
    Decisive step, so step 0 stays when an agent wrote it, even if it holds the question."""
    fake_model(monkeypatch, ["upper half"] * 4)
    run = make_run(10, task_at_step_0=False)
    run.steps[0] = data.Step(index=0, agent="Excel_Expert", text="The task is: Made-up task? I will start by ...")

    answer = binarysearchV2.run_binary_search(run, run_number=0, log_folder=tmp_path)

    assert binarysearchV2.step_zero_is_the_task(run) is False
    assert answer == 0


# ---------- Everything else stays as in binarysearch.py ----------
def test_every_call_uses_the_same_settings_as_binarysearch(monkeypatch, tmp_path):
    """Every call uses the debater model, temperature 0.7, seed 42, their system prompt and their reply limit."""
    calls = fake_model(monkeypatch, ["upper half"] * 4)

    binarysearchV2.run_binary_search(make_run(10), run_number=0, log_folder=tmp_path)

    assert {call["model"] for call in calls} == {settings.DEBATER_MODEL}
    assert {call["temperature"] for call in calls} == {0.7}
    assert {call["seed"] for call in calls} == {42}
    assert {call["reply_limit"] for call in calls} == {1024}
    assert {call["system_prompt"] for call in calls} == {"You are a helpful assistant skilled in analyzing conversations."}


def test_a_failed_reply_still_keeps_the_earlier_half(monkeypatch, tmp_path):
    """A reply that is not valid JSON keeps the upper half, as in binarysearch.py."""
    fake_model(monkeypatch, [None, "upper half", "upper half", "upper half"])

    answer = binarysearchV2.run_binary_search(make_run(10), run_number=0, log_folder=tmp_path)

    assert answer == 1
    assert "- Round 1: steps 1 to 9, no usable reply (not valid JSON) so upper half, kept 1 to 5" in log_text_of(tmp_path)


# ---------- The log ----------
def test_the_log_says_whether_step_0_was_left_out(monkeypatch, tmp_path):
    """The log has its own title, the rounds, and a line saying whether step 0 was left out."""
    fake_model(monkeypatch, ["lower half", "upper half", "lower half"])

    binarysearchV2.run_binary_search(make_run(10), run_number=0, log_folder=tmp_path)

    log_text = log_text_of(tmp_path)
    assert log_text.startswith("# Binary search V2: run 0 (made_up.json)")
    assert "- Step 0 left out: yes, it is the task" in log_text
    assert "- Round 1: steps 1 to 9, lower half, kept 6 to 9" in log_text
    assert "- Agent at the answer: WebSurfer" in log_text


def test_the_log_says_when_step_0_stayed(monkeypatch, tmp_path):
    """When step 0 is an agent's turn, the log says it stayed in the search."""
    fake_model(monkeypatch, ["upper half"] * 4)

    binarysearchV2.run_binary_search(make_run(10, task_at_step_0=False), run_number=0, log_folder=tmp_path)

    assert "- Step 0 left out: no, it is an agent's turn" in log_text_of(tmp_path)


if __name__ == "__main__":
    # Here we run every test in this file when you press play on it.
    pytest.main([__file__, "-v"])
