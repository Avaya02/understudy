"""The four routing modes: who answers a request, and when the student's answer is trusted."""

import asyncio
import hashlib
import time
from dataclasses import dataclass

from understudy.checker import check_reply
from understudy.evaluate import parse_or_none, score_fields
from understudy.models.base import AsyncModelClient, ModelError, ModelResponse
from understudy.router.schemas import Mode, RoutingInfo

BUCKET_COUNT = 2**64


def in_canary(key: str, share: float) -> bool:
    """Hash a request into the canary group, so the same request always lands the same way."""
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:8], "big") / BUCKET_COUNT
    return bucket < share


async def try_call(
    client: AsyncModelClient, system_prompt: str, user_prompt: str
) -> tuple[ModelResponse | None, str]:
    """Call a model; on failure return no response and the reason, instead of raising."""
    try:
        return await client.acomplete(system_prompt, user_prompt), ""
    except ModelError as error:
        return None, str(error)


@dataclass(frozen=True)
class Routed:
    """The answer that was served, and what the router did to get it."""

    response: ModelResponse
    info: RoutingInfo


@dataclass
class Router:
    """Holds the two models and the mode, and decides who answers each request."""

    student: AsyncModelClient
    big: AsyncModelClient
    mode: Mode
    canary_share: float

    async def route(self, system_prompt: str, user_prompt: str, run_id: str = "live") -> Routed:
        """Answer one request. Raises ModelError only when the big model itself fails."""
        started = time.perf_counter()
        if self.mode == Mode.SHADOW:
            response, fields = await self.shadow(system_prompt, user_prompt)
        elif self.mode == Mode.FULL or (
            self.mode == Mode.CANARY and in_canary(user_prompt, self.canary_share)
        ):
            response, fields = await self.student_first(system_prompt, user_prompt)
        else:
            big_answer = await self.big.acomplete(system_prompt, user_prompt)
            response, fields = big_answer, {"served_by": "big", "cost_usd": big_answer.cost_usd}
        info = RoutingInfo(
            run_id=run_id,
            mode=self.mode,
            latency_ms=round((time.perf_counter() - started) * 1000),
            **fields,
        )
        return Routed(response=response, info=info)

    async def shadow(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[ModelResponse, dict[str, object]]:
        """Serve the big model's answer; run the student beside it and record how they compare."""
        student_call = try_call(self.student, system_prompt, user_prompt)
        big_call = self.big.acomplete(system_prompt, user_prompt)
        (student_answer, student_error), big_answer = await asyncio.gather(student_call, big_call)
        if student_answer is None:
            return big_answer, {
                "served_by": "big",
                "student_passed": False,
                "student_error": student_error,
                "cost_usd": big_answer.cost_usd,
            }
        failed = failed_fields(student_answer.text, user_prompt)
        return big_answer, {
            "served_by": "big",
            "student_passed": not failed,
            "failed_fields": failed,
            "agreement": agreement(student_answer.text, big_answer.text),
            "cost_usd": big_answer.cost_usd + student_answer.cost_usd,
        }

    async def student_first(
        self, system_prompt: str, user_prompt: str
    ) -> tuple[ModelResponse, dict[str, object]]:
        """Serve the student's answer if the checker passes it; else fall back to the big model."""
        student_answer, student_error = await try_call(self.student, system_prompt, user_prompt)
        if student_answer is not None:
            failed = failed_fields(student_answer.text, user_prompt)
            if not failed:
                return student_answer, {
                    "served_by": "student",
                    "student_passed": True,
                    "cost_usd": student_answer.cost_usd,
                }
        else:
            failed = []
        big_answer = await self.big.acomplete(system_prompt, user_prompt)
        student_cost = student_answer.cost_usd if student_answer else 0.0
        return big_answer, {
            "served_by": "big",
            "fallback": True,
            "student_passed": False,
            "failed_fields": failed,
            "student_error": student_error,
            "cost_usd": student_cost + big_answer.cost_usd,
        }


def failed_fields(reply_text: str, invoice_text: str) -> list[str]:
    """Names of the fields the checker rejects. The invoice text is the request itself."""
    return [result.field for result in check_reply(reply_text, invoice_text) if not result.passed]


def agreement(student_text: str, big_text: str) -> float | None:
    """Share of fields where the student matched the big model, or None if it gave no answer."""
    big_extraction = parse_or_none(big_text)
    if big_extraction is None:
        return None
    matches = score_fields(parse_or_none(student_text), big_extraction)
    return sum(matches.values()) / len(matches)
