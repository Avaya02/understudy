"""What the rest of the kit needs to know about a job. A new job fills in one Job object."""

import importlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from understudy.config import ConfigError
from understudy.models.base import ModelError
from understudy.schemas import CheckResult, Example


def same_value(field_name: str, predicted: object, expected: object) -> bool:
    """The default way to compare one field with the answer key: it must be equal."""
    return predicted == expected


@dataclass(frozen=True)
class Job:
    """One narrow job: the answer's shape, how to ask for it, and the rules that check it."""

    answer_model: type[BaseModel]
    # Instructions for the model. {schema} is replaced by the answer's JSON Schema.
    instructions: str
    # Printed before the input text in every request.
    request: str
    # The label-free rules: (answer, input text) -> one result per field.
    check: Callable[[BaseModel, str], list[CheckResult]]
    same_value: Callable[[str, object, object], bool] = same_value
    # Optional: makes synthetic examples from (count, seed, layout). Not needed with real logs.
    generate: Callable[[int, int, str], list[Example]] | None = None
    layouts: list[str] = field(default_factory=list)
    # Optional: answers with plain rules and no model, as the baseline to beat.
    baseline: Callable[[str], BaseModel] | None = None

    @property
    def fields(self) -> list[str]:
        """The answer's top-level fields, in order."""
        return list(self.answer_model.model_fields)

    @property
    def example_model(self) -> type[Example]:
        """The Example shape whose answer key has this job's fields."""
        return Example[self.answer_model]

    def system_prompt(self) -> str:
        """The instructions, with the JSON Schema generated from the answer model."""
        schema_text = json.dumps(self.answer_model.model_json_schema(), indent=2)
        return self.instructions.replace("{schema}", schema_text)

    def user_prompt(self, input_text: str) -> str:
        """The message that carries one input."""
        return self.request + input_text

    def input_text(self, user_prompt: str) -> str:
        """Undo user_prompt. A prompt written some other way comes back whole."""
        return user_prompt.removeprefix(self.request)

    def parse(self, reply_text: str) -> BaseModel:
        """Turn a model's reply into an answer, or raise ModelError saying why not."""
        # Models sometimes wrap the JSON in ``` fences or add text around it.
        start = reply_text.find("{")
        end = reply_text.rfind("}")
        if start == -1 or end < start:
            raise ModelError("The reply contains no JSON object.")
        try:
            return self.answer_model.model_validate_json(reply_text[start : end + 1])
        except ValidationError as error:
            name = self.answer_model.__name__
            raise ModelError(f"The reply does not match the {name} schema:\n{error}") from error

    def parse_or_none(self, reply_text: str) -> BaseModel | None:
        """Parse a reply, or return None when it is not a valid answer."""
        try:
            return self.parse(reply_text)
        except ModelError:
            return None

    def check_reply(self, reply_text: str, input_text: str) -> list[CheckResult]:
        """Parse a model's reply and run the rules. An unreadable reply fails every field."""
        try:
            answer = self.parse(reply_text)
        except ModelError as error:
            reason = str(error).splitlines()[0]
            return [CheckResult(field=name, passed=False, reason=reason) for name in self.fields]
        return self.check(answer, input_text)

    def score(self, predicted: BaseModel | None, expected: BaseModel) -> dict[str, bool]:
        """Compare with the answer key: field -> correct. No answer gets every field wrong."""
        if predicted is None:
            return dict.fromkeys(self.fields, False)
        scores = {}
        for name in self.fields:
            scores[name] = self.same_value(name, getattr(predicted, name), getattr(expected, name))
        return scores


def load_job(package: str) -> Job:
    """Import the JOB object from a job's folder, e.g. understudy.jobs.gst_invoice."""
    try:
        module = importlib.import_module(f"{package}.job")
    except ModuleNotFoundError as error:
        raise ConfigError(f"No job found at '{package}': {error}") from error
    return module.JOB
