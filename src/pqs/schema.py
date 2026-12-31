from typing import Literal

from pydantic import BaseModel, model_validator


class Persona(BaseModel):
    id: str
    description: str = ""
    attributes: dict[str, list[str]]


class Prompt(BaseModel):
    id: str
    persona_id: str
    category: Literal["keyword", "standard", "conversational"]
    details: dict[str, str]
    intent: str = ""
    trigger: str = ""
    text: str


class PromptSet(BaseModel):
    """All the prompts generated for one study."""

    language: str
    subject: str
    market: str = ""
    intents: list[str] = []
    triggers: list[str] = []
    personas: list[Persona]
    prompts: list[Prompt]
    synonyms: dict[str, list[str]] = {}  # optional word -> alternatives, used when a value has no rule
    match: dict[str, dict[str, str]] = {}  # regex per detail value, intent and trigger for this domain

    @model_validator(mode="after")
    def check_references(self) -> "PromptSet":
        personas = {p.id: p for p in self.personas}
        if len({q.id for q in self.prompts}) != len(self.prompts):
            raise ValueError("duplicate prompt id")
        for q in self.prompts:
            if q.persona_id not in personas:
                raise ValueError(f"{q.id}: unknown persona")
            if (q.intent and q.intent not in self.intents) or (q.trigger and q.trigger not in self.triggers):
                raise ValueError(f"{q.id}: unknown intent or trigger")
            for name, value in q.details.items():
                if value not in personas[q.persona_id].attributes.get(name, []):
                    raise ValueError(f"{q.id}: {name}={value} is not in the persona")
        return self
