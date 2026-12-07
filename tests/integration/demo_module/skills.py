"""Skills run in a spawned child process, so the test steers them through files, not events."""

import time
from pathlib import Path

from claudechestra.interfaces import SkillContext
from claudechestra.models import Risk, SkillResult, StepPreview
from pydantic import BaseModel

STARTED = "started"
RELEASE = "release"
WAIT_LIMIT_S = 30


class NoInputs(BaseModel):
    pass


class Wait:
    """Writes ``started`` to its output dir, then waits (up to 30 s) for a ``release`` file."""

    name = "demo.wait"
    description = "Wait until released."
    risk: Risk = "write"
    inputs: type[BaseModel] = NoInputs

    def preview(self, inputs: BaseModel, output_dir: Path) -> StepPreview:
        return StepPreview(outputs=[str(output_dir / STARTED)], commands=[])

    def run(self, ctx: SkillContext, inputs: BaseModel) -> SkillResult:
        started = ctx.files.write_new(ctx.files.output_path(STARTED), "")
        release = ctx.files.output_path(RELEASE)
        deadline = time.monotonic() + WAIT_LIMIT_S
        while not release.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        return SkillResult(outputs=[str(started)], message="released")


class Fail:
    """Always raises, so the run fails."""

    name = "demo.fail"
    description = "Fail on purpose."
    risk: Risk = "write"
    inputs: type[BaseModel] = NoInputs

    def preview(self, inputs: BaseModel, output_dir: Path) -> StepPreview:
        return StepPreview(outputs=[], commands=[])

    def run(self, ctx: SkillContext, inputs: BaseModel) -> SkillResult:
        raise RuntimeError("demo failure")
