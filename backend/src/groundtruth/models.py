import re
import subprocess
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, Field, model_validator


RAGAS_CHECKS = frozenset({
    "ragas_faithfulness", "ragas_answer_relevancy", "ragas_context_precision",
})


class Check(BaseModel):
    type: Literal[
        "json_valid", "json_field_equals", "json_array_equals_unordered", "number_in_range", "contains_any",
        "contains_all", "not_contains", "regex", "max_length", "no_pii",
        "semantic_similarity", "judge",
        "ragas_faithfulness", "ragas_answer_relevancy", "ragas_context_precision",
    ]
    path: str | None = None
    value: Any = None
    min: float | None = None
    max: float | None = None
    values: list[str] | None = None
    pattern: str | None = None
    chars: int | None = Field(default=None, ge=0)
    rubric: str | None = None
    min_score: float | None = Field(default=None, ge=1, le=5)

    @model_validator(mode="after")
    def validate_parameters(self):
        required = {
            "json_field_equals": ("path", "value"),
            "json_array_equals_unordered": ("path", "value"),
            "number_in_range": ("path", "min", "max"),
            "contains_any": ("values",),
            "contains_all": ("values",),
            "not_contains": ("values",),
            "regex": ("pattern",),
            "max_length": ("chars",),
            "semantic_similarity": ("min",),
            "judge": ("rubric",),
        }
        for name in required.get(self.type, ()):
            if name not in self.model_fields_set or (name != "value" and getattr(self, name) is None):
                raise ValueError(f"{self.type} requiert {name}")
        if self.type == "json_array_equals_unordered" and not isinstance(self.value, list):
            raise ValueError("json_array_equals_unordered requiert une liste")
        if self.type == "number_in_range" and self.min > self.max:
            raise ValueError("Intervalle inverse")
        if self.type == "semantic_similarity" and not -1 <= self.min <= 1:
            raise ValueError("Cosinus hors limites")
        if self.type in RAGAS_CHECKS and (self.min is None or not 0 <= self.min <= 1):
            raise ValueError(f"{self.type} requiert min entre 0 et 1")
        if self.pattern is not None:
            compile_pattern(self.pattern)
        return self


def compile_pattern(pattern: str):
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ValueError(str(exc)) from exc


class Task(BaseModel):
    id: str
    system: str
    description: str = ""
    output: Literal["json", "text"]
    checks: list[Check] = Field(default_factory=list)


class Case(BaseModel):
    id: str
    task: str
    input: str
    critical: bool = False
    reference: str | None = None
    context: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)


Probability = Annotated[float, Field(ge=0, le=1)]


class Thresholds(BaseModel):
    min_case_pass_rate: Probability = 0.5
    max_pass_rate_drop: Probability = 0.05
    alpha: Probability = 0.05
    block_on_critical: bool = True
    judge_min_score: float = Field(default=3.5, ge=1, le=5)


class Replacement(BaseModel):
    source: str = Field(alias="from", min_length=1)
    to: str


class StubRuleIndex(BaseModel):
    task: str
    index: int = Field(ge=0)


class MutationAction(BaseModel, extra="forbid"):
    drop_prompt_line: int | None = Field(default=None, ge=1)
    replace_prompt: Replacement | None = None
    swap_model: str | None = None
    set_option: dict[str, Any] | None = None
    drop_stub_rule: StubRuleIndex | None = None
    noop_whitespace: Literal[True] | None = None

    @model_validator(mode="after")
    def validate_action(self):
        if len(self.model_dump(exclude_none=True)) != 1:
            raise ValueError("Une mutation requiert une action")
        return self


Provider = Literal["ollama", "openai", "stub"]


class Mutation(BaseModel):
    id: str
    label: Literal["regression", "neutral"]
    providers: list[Provider] | None = None
    description: str = ""
    apply: MutationAction


class DomainPack(BaseModel):
    id: str
    name: str
    language: str
    description: str = ""
    tasks: list[Task] = Field(min_length=1)
    thresholds: Thresholds = Field(default_factory=Thresholds)
    pii_patterns: list[str] = Field(default_factory=list)
    cases: list[Case] = Field(min_length=1)
    mutations: list[Mutation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_pack(self):
        for entries in (self.tasks, self.cases, self.mutations):
            if len({entry.id for entry in entries}) != len(entries):
                raise ValueError("Identifiants dupliques")
        task_ids = {task.id for task in self.tasks}
        for case in self.cases:
            if case.task not in task_ids:
                raise ValueError(f"Tache inconnue : {case.task}")
        for pattern in self.pii_patterns:
            compile_pattern(pattern)
        return self


class StubRule(BaseModel):
    if_any: list[str]
    then: str
    if_prompt_contains: str | None = None


class Target(BaseModel):
    name: str
    provider: Provider
    model: str = ""
    base_url: str | None = None
    system_prompt: str = ""
    prompts: dict[str, str] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)
    # Mode réflexion des modèles qui raisonnent (Ollama « think ») : false, true, ou low|medium|high.
    # Absent : comportement par défaut du modèle. Fait partie de la configuration testée.
    think: bool | str | None = None
    stub_rules: dict[str, list[StubRule]] = Field(default_factory=dict)
    stub_default: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def require_model(self):
        if self.provider != "stub" and not self.model.strip():
            raise ValueError("Le modèle est obligatoire pour ce fournisseur")
        return self


def read_yaml(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_pack(directory: str | Path) -> DomainPack:
    directory = Path(directory)
    data = read_yaml(directory / "pack.yaml")
    if not isinstance(data, dict):
        raise ValueError("pack.yaml doit contenir un objet")
    cases = []
    for path in sorted((directory / "cases").glob("*.yaml")):
        entries = read_yaml(path)
        if not isinstance(entries, list):
            raise ValueError(f"{path} doit contenir une liste")
        cases.extend(entries)
    mutations = directory / "mutations.yaml"
    return DomainPack.model_validate({
        **data, "cases": cases, "mutations": read_yaml(mutations) if mutations.exists() else [],
    })


def load_target(source: str, *, cwd: Path | None = None) -> Target:
    if source.startswith("git:"):
        _, ref, path = source.split(":", 2)
        if not ref or not path or ":" in path:
            raise ValueError("Syntaxe attendue : git:ref:chemin")
        result = subprocess.run(
            ["git", "show", "--end-of-options", f"{ref}:{path}"],
            cwd=cwd, check=True, capture_output=True, timeout=5,
        )
        return Target.model_validate(yaml.safe_load(result.stdout.decode("utf-8")))
    return Target.model_validate(read_yaml((cwd or Path.cwd()) / source))
