"""Binary search V2: the Who&When binary search from binarysearch.py, with one change. When step 0 is the task
(the human asking the question, as in every Who&When Hand-Crafted run), the search starts at step 1.

Everything in this file is built specifically for Visual Studio Code on a Mac.

Why:
    In the Hand-Crafted runs step 0 is the task, and no labelled Decisive step is ever step 0. binarysearch.py keeps
    step 0 in the search, as the authors' code does, so a model that always answers "upper half" ends on step 0,
    an answer that can never be right. The model still reads the task, because the prompt gives it on its own line
    ("The problem to address is as follows: ..."). Only the copy of the task at step 0 is left out of the steps.

What stays the same as binarysearch.py:
    The authors' prompt, system prompt and answer format, the model, temperature 0.7, seed 42, the 1,024-token reply
    limit, how the middle is chosen, and a failed reply keeping the upper half. This file reuses those parts of
    binarysearch.py, so the two methods can only differ in where the search starts.

When step 0 stays in:
    - Step 0 is an agent's turn, as in the Who&When Algorithm-Generated runs, where step 0 can be the answer.
      Their first agent often repeats the task, so step 0 counts as the task only when the agent is "human".
    - The run has only one step, so there is nothing else to choose.

Report this as a change from the authors' code: they start every search at step 0.

How to use it:
    Press play on this file. It runs binary search V2 on the pilot run (data/splits/pilot.json, run 36) with the live
    model and writes the log to runs/binary_search_v2/<date>/run_<number>_<time>.md. If this project's Ollama server
    is not running, it starts it and stops it again at the end.
"""

from datetime import datetime
from pathlib import Path
import json
import sys

# Here we add the project folder and this folder to Python's search path, so this file can import runV2.py, data.py
# and binarysearch.py when you press play on it from inside methods/.
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_FOLDER))
sys.path.insert(0, str(PROJECT_FOLDER / "methods"))
import data
import runV2
import binarysearch


# ---------- The change ----------
def step_zero_is_the_task(run: data.Trajectory) -> bool:
    """Say whether step 0 is the task itself: the human wrote it and its text holds the whole question."""
    question = run.question.strip()
    first_step = run.steps[0]

    # Here an empty question never counts as a match, because an empty text is found inside any text.
    if not question:
        return False

    # Here we also ask who wrote step 0. In Algorithm-Generated runs the first agent often repeats the task in its
    # own turn, and that turn can be the Decisive step, so only the human's step 0 counts as the task.
    written_by_the_human = first_step.agent == "human"
    return written_by_the_human and question in first_step.text


def first_step_of_the_search(run: data.Trajectory) -> int:
    """Return the step the search starts at: 1 when step 0 is the task and there is another step, otherwise 0."""
    has_more_than_one_step = len(run.steps) > 1
    if has_more_than_one_step and step_zero_is_the_task(run):
        return 1
    return 0


# ---------- The method ----------
def run_binary_search(run: data.Trajectory, run_number: int, log_folder: Path) -> int:
    """Run binary search V2 on one run, write its log, and return the one step left at the end."""
    log = []
    round_lines = []

    # Here the search starts at step 1 when step 0 is the task, and at step 0 otherwise.
    first_step = first_step_of_the_search(run)
    last_step = len(run.steps) - 1
    round_number = 0

    # Here we note in the log whether step 0 was left out, so every result says which search it came from.
    if first_step == 1:
        step_zero_line = "Step 0 left out: yes, it is the task"
    else:
        step_zero_line = "Step 0 left out: no, it is an agent's turn"

    while first_step < last_step:
        round_number += 1
        middle_step = binarysearch.middle_of(first_step, last_step)
        half, choice_text = binarysearch.ask_which_half(run, first_step, last_step, middle_step, log)
        range_text = f"steps {first_step} to {last_step}"

        # Here the upper half is the earlier steps, middle step included; the lower half is the later steps.
        if half == "upper half":
            last_step = middle_step
        else:
            first_step = middle_step + 1
        round_lines.append(f"Round {round_number}: {range_text}, {choice_text}, kept {first_step} to {last_step}")

    # Here the one step left is the answer, and we note which agent took it.
    answer = first_step
    extra_result_lines = [step_zero_line] + round_lines
    extra_result_lines += [f"Rounds: {round_number}", f"Agent at the answer: {run.steps[answer].agent}"]
    runV2.write_log(log, log_folder, "Binary search V2", run_number, run, answer, extra_result_lines)
    return answer


if __name__ == "__main__":
    # Here we borrow the start and stop scripts' functions; they live in setup/, so we add that folder to the search path.
    sys.path.insert(0, str(PROJECT_FOLDER / "setup"))
    from start_ollama_server import start_ollama_server
    from stop_ollama_server import stop_ollama_server

    # Here we put today's logs in one folder per day: runs/binary_search_v2/<date>/.
    log_folder = PROJECT_FOLDER / "runs" / "binary_search_v2" / datetime.now().strftime("%Y-%m-%d")

    started_here = start_ollama_server()
    print(f"Start: {datetime.now():%H:%M:%S}")
    print("-------Starting binary search V2-------")
    # Here "try ... finally" makes sure the server we started is stopped even if something below fails.
    try:
        # Here we read the pilot run from data/splits/pilot.json (run 36).
        pilot_entry = json.loads((data.SPLITS_FOLDER / "pilot.json").read_text())[0]
        pilot_run = data.read_who_and_when_file(data.WHO_AND_WHEN_FOLDER / pilot_entry["file"])

        # Here we run binary search V2 on the pilot run; it writes its own log into log_folder.
        answer = run_binary_search(pilot_run, pilot_entry["number"], log_folder)
        print(f"Run {pilot_entry['number']}: answer = step {answer}, labelled Decisive step = {pilot_run.decisive_step}")
        print(f"Log folder: {log_folder}")
    finally:
        if started_here:
            stop_ollama_server()
    print("-------Finished binary search V2-------")
    print(f"End: {datetime.now():%H:%M:%S}")
