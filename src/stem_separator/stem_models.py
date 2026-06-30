from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class StemMode(StrEnum):
    VOCAL_INSTRUMENTAL = "vocal_instrumental"
    FOUR_STEMS = "four_stems"


@dataclass(frozen=True, slots=True)
class StemModelDefinition:
    model_id: str
    name: str
    backend: str
    mode: StemMode
    description: str
    installed: bool = False
    experimental: bool = True


class StemModelRegistry:
    """Registro de modelos reales disponibles en el separador."""

    def __init__(self):
        self._models: dict[str, StemModelDefinition] = {}
        self.register_defaults()

    def register_defaults(self):
        self.register(
            StemModelDefinition(
                model_id="demucs_htdemucs_probe",
                name="Demucs htdemucs (4 stems)",
                backend="demucs",
                mode=StemMode.FOUR_STEMS,
                description="Separacion real 4 stems con Demucs. Requiere .venv_demucs valido.",
                installed=False,
            )
        )
        self.register(
            StemModelDefinition(
                model_id="demucs_htdemucs_vocal_instrumental",
                name="Demucs Voz + Instrumental",
                backend="demucs",
                mode=StemMode.VOCAL_INSTRUMENTAL,
                description="Separacion real vocals + instrumental usando Demucs --two-stems vocals.",
                installed=False,
            )
        )
        self.register(
            StemModelDefinition(
                model_id="mdx_compatible_vocal_instrumental",
                name="MDXNet Voz + Instrumental",
                backend="mdx",
                mode=StemMode.VOCAL_INSTRUMENTAL,
                description="Separacion vocal/instrumental usando audio-separator y modelos en models/mdx/.",
                installed=False,
            )
        )

    def register(self, model: StemModelDefinition):
        self._models[model.model_id] = model

    def get(self, model_id: str) -> StemModelDefinition | None:
        return self._models.get(model_id)

    def all(self) -> list[StemModelDefinition]:
        return list(self._models.values())

    def installed(self) -> list[StemModelDefinition]:
        return [model for model in self._models.values() if model.installed]
