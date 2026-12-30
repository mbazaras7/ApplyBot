"""Turning the saved profile into a run's inputs."""

from applybot.service.runs import RunInputs
from applybot.storage.models import Fact, FactKind
from applybot.storage.profile import ProfileStore

# The order and headings facts are shown to the model in.
KIND_TITLES = {
    FactKind.experience: "Experience",
    FactKind.project: "Projects",
    FactKind.skill: "Skills",
    FactKind.course: "Courses",
    FactKind.other: "Other",
}


class NoCvError(ValueError):
    """There's no saved CV to tailor."""


def profile_inputs(
    store: ProfileStore,
    *,
    cv: tuple[str, str] | None = None,
    facts: str | None = None,
    custom_prompt: str | None = None,
) -> RunInputs:
    """A run's inputs from the saved profile, apart from the job. A CV (its text and file
    name), facts or instructions given here are used instead of the saved ones."""
    if cv is None:
        saved = store.active_cv()
        if saved is None:
            raise NoCvError("No base CV yet: upload one to your profile first.")
        cv = saved.tex, saved.filename
    return RunInputs(
        cv_tex=cv[0],
        cv_filename=cv[1],
        facts=facts if facts is not None else facts_text(store.list_facts()),
        custom_prompt=(
            custom_prompt if custom_prompt is not None else store.get_profile().instructions
        ),
    )


def facts_text(facts: list[Fact]) -> str:
    """The facts as Markdown grouped by kind, e.g. "Projects:\\n- Built a Rust CLI".

    This is the text the model sees and the run stores, so a run still shows the facts
    it used after the profile changes. "" when there are no facts.
    """
    sections = []
    for kind, title in KIND_TITLES.items():
        items = [fact.text.strip() for fact in facts if fact.kind == kind and fact.text.strip()]
        if items:
            sections.append(f"{title}:\n" + "\n".join(f"- {item}" for item in items))
    return "\n\n".join(sections)
