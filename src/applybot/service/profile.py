"""Turning the saved profile into a run's inputs."""

from applybot.storage.models import Fact, FactKind

# The order and headings facts are shown to the model in.
KIND_TITLES = {
    FactKind.experience: "Experience",
    FactKind.project: "Projects",
    FactKind.skill: "Skills",
    FactKind.course: "Courses",
    FactKind.other: "Other",
}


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
