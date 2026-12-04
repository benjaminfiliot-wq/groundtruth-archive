import re
import subprocess
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

# Version du schéma des packs (pack.yaml) et des cibles (targets/*.yaml), voir docs/ARCHITECTURE.md § 2 et 3.
# Un fichier sans `schema_version` est lu comme la version 1. Une version inconnue est refusée.
SCHEMA_VERSION = 1
SUPPORTED_SCHEMA_VERSIONS = (1,)


class InvalidDefinition(ValueError):
    """Pack ou cible illisible ou non conforme au schéma ; le message est destiné à l'utilisateur."""


class Strict(BaseModel):
    """Base des définitions chargées depuis des fichiers : une clé inconnue est une faute de frappe."""

    model_config = ConfigDict(extra="forbid")


def check_schema_version(value: int) -> int:
    if value not in SUPPORTED_SCHEMA_VERSIONS:
        known = ", ".join(str(version) for version in SUPPORTED_SCHEMA_VERSIONS)
        raise ValueError(f"schema_version {value} non pris en charge (versions connues : {known})")
    return value


RAGAS_CHECKS = frozenset({
    "ragas_faithfulness", "ragas_answer_relevancy", "ragas_context_precision",
})


class Check(Strict):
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


class Task(Strict):
    id: str
    system: str
    description: str = ""
    output: Literal["json", "text"]
    checks: list[Check] = Field(default_factory=list)


class Case(Strict):
    id: str
    task: str
    input: str
    critical: bool = False
    reference: str | None = None
    context: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)


Probability = Annotated[float, Field(ge=0, le=1)]


class Thresholds(Strict):
    min_case_pass_rate: Probability = 0.5
    max_pass_rate_drop: Probability = 0.05
    alpha: Probability = 0.05
    block_on_critical: bool = True
    judge_min_score: float = Field(default=3.5, ge=1, le=5)


class Replacement(Strict):
    source: str = Field(alias="from", min_length=1)
    to: str


class StubRuleIndex(Strict):
    task: str
    index: int = Field(ge=0)


class MutationAction(Strict):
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


class Mutation(Strict):
    id: str
    label: Literal["regression", "neutral"]
    providers: list[Provider] | None = None
    description: str = ""
    apply: MutationAction


class DomainPack(Strict):
    schema_version: int = Field(default=SCHEMA_VERSION, strict=True)
    id: str
    name: str
    language: str
    description: str = ""
    tasks: list[Task] = Field(min_length=1)
    thresholds: Thresholds = Field(default_factory=Thresholds)
    pii_patterns: list[str] = Field(default_factory=list)
    cases: list[Case] = Field(min_length=1)
    mutations: list[Mutation] = Field(default_factory=list)

    _schema_version = field_validator("schema_version")(check_schema_version)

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


class StubRule(Strict):
    if_any: list[str]
    then: str
    if_prompt_contains: str | None = None


class Target(Strict):
    schema_version: int = Field(default=SCHEMA_VERSION, strict=True)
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

    _schema_version = field_validator("schema_version")(check_schema_version)

    @model_validator(mode="after")
    def require_model(self):
        if self.provider != "stub" and not self.model.strip():
            raise ValueError("Le modèle est obligatoire pour ce fournisseur")
        return self


def read_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f" (ligne {mark.line + 1})" if mark else ""
        raise InvalidDefinition(f"{path.name} : YAML invalide{where}") from exc
    except UnicodeDecodeError as exc:
        raise InvalidDefinition(f"{path.name} : encodage UTF-8 attendu") from exc


def validate_definition(model, data, label: str):
    """Valide `data` avec `model` ; le message liste les chemins et les raisons, jamais les valeurs."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or '(racine)'} : {error['msg']}"
            for error in exc.errors(include_url=False, include_input=False)[:5]
        )
        extra = f" (+{exc.error_count() - 5} autres)" if exc.error_count() > 5 else ""
        raise InvalidDefinition(f"{label} invalide : {details}{extra}") from exc


def load_pack(directory: str | Path) -> DomainPack:
    directory = Path(directory)
    data = read_yaml(directory / "pack.yaml")
    if not isinstance(data, dict):
        raise InvalidDefinition("pack.yaml doit contenir un objet")
    cases = []
    cases_dir = directory / "cases"
    for path in sorted(cases_dir.glob("*")):
        if path.suffix != ".yaml":
            raise InvalidDefinition(f"cases/{path.name} : seuls les fichiers .yaml sont lus")
        entries = read_yaml(path)
        if not isinstance(entries, list):
            raise InvalidDefinition(f"cases/{path.name} doit contenir une liste")
        cases.extend(entries)
    mutations = directory / "mutations.yaml"
    loaded = read_yaml(mutations) if mutations.exists() else []
    if not isinstance(loaded, list):
        raise InvalidDefinition("mutations.yaml doit contenir une liste")
    return validate_definition(DomainPack, {**data, "cases": cases, "mutations": loaded}, f"Pack {directory.name}")


def load_target(source: str, *, cwd: Path | None = None) -> Target:
    if source.startswith("git:"):
        _, ref, path = source.split(":", 2)
        if not ref or not path or ":" in path:
            raise ValueError("Syntaxe attendue : git:ref:chemin")
        result = subprocess.run(
            ["git", "show", "--end-of-options", f"{ref}:{path}"],
            cwd=cwd, check=True, capture_output=True, timeout=5,
        )
        try:
            data = yaml.safe_load(result.stdout.decode("utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError) as exc:
            raise InvalidDefinition(f"{path} : YAML invalide") from exc
        label = f"Cible {path}"
    else:
        path = (cwd or Path.cwd()) / source
        data, label = read_yaml(path), f"Cible {path.name}"
    if not isinstance(data, dict):
        raise InvalidDefinition(f"{label} : le fichier doit contenir un objet")
    return validate_definition(Target, data, label)
