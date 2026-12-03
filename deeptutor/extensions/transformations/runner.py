"""Execute Zone 3a transformation prompts against DeepTutor's LLM stack."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from deeptutor.extensions.transformations.store import TransformationStore

CompleteFunc = Callable[[str, str], Awaitable[str]]

_EXECUTE_TEMPLATE_DIR = (
    Path(__file__).resolve().parents[1]
    / "_upstream"
    / "open_notebook"
    / "prompts"
    / "transformation"
)


def render_transformation_prompt(instructions: str) -> str:
    """Render Zone 3a ``prompts/transformation/execute.jinja`` with ``instructions``."""
    env = Environment(
        loader=FileSystemLoader(str(_EXECUTE_TEMPLATE_DIR)),
        autoescape=False,
    )
    template = env.get_template("execute.jinja")
    return template.render(instructions=instructions.strip())


async def _default_complete(prompt: str, system_prompt: str) -> str:
    from deeptutor.services.llm.factory import complete

    return await complete(prompt, system_prompt=system_prompt)


async def run_transformation(
    *,
    store: TransformationStore,
    source_id: str,
    input_text: str,
    transformation_id: str | None = None,
    transformation_name: str | None = None,
    title: str = "",
    url: str = "",
    complete_func: CompleteFunc | None = None,
) -> dict[str, Any]:
    """Run a transformation on ``input_text`` and persist the resulting insight card."""
    clean_input = input_text.strip()
    if not clean_input:
        raise ValueError("input_text must not be empty.")

    transformation: dict[str, Any] | None = None
    if transformation_id:
        transformation = await store.get_transformation(transformation_id)
    elif transformation_name:
        transformation = await store.get_transformation_by_name(transformation_name)
    if transformation is None:
        target = transformation_id or transformation_name or "(none)"
        raise ValueError(f"Transformation not found: {target}")

    system_prompt = render_transformation_prompt(transformation["prompt"])
    caller = complete_func or _default_complete
    output_text = (await caller(clean_input, system_prompt)).strip()
    if not output_text:
        raise RuntimeError("Transformation LLM returned empty output.")

    card_title = title.strip() or transformation["title"]
    return await store.save_insight(
        source_id=source_id,
        transformation_id=transformation["id"],
        title=card_title,
        content=output_text,
        url=url,
    )
