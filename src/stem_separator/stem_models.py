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
    """
    Registro de modelos disponibles en la app.

    v36.0 solo activa el backend mock. Los modelos reales se conectarán después.
    """

    def __init__(self):
        self._models: dict[str, StemModelDefinition] = {}
        self.register_defaults()

    def register_defaults(self):
        self.register(
            StemModelDefinition(
                model_id="mock_vocal_instrumental",
                name="Demo - Voz / Instrumental",
                backend="mock",
                mode=StemMode.VOCAL_INSTRUMENTAL,
                description="Simula separación en vocals + instrumental. No genera audio real.",
                installed=True,
            )
        )
        self.register(
            StemModelDefinition(
                model_id="mock_4stems",
                name="Demo - 4 stems",
                backend="mock",
                mode=StemMode.FOUR_STEMS,
                description="Simula separación en vocals, drums, bass y other. No genera audio real.",
                installed=True,
            )
        )
        self.register(
            StemModelDefinition(
                model_id="demucs_htdemucs_probe",
                name="Demucs htdemucs (real)",
                backend="demucs",
                mode=StemMode.FOUR_STEMS,
                description="Separación real 4 stems con Demucs. Requiere comprobar Demucs y .venv_demucs válido.",
                installed=False,
            )
        )
        self.register(
            StemModelDefinition(
                model_id="uvr_mdx_future",
                name="UVR / MDX vocal model (futuro)",
                backend="uvr_mdx",
                mode=StemMode.VOCAL_INSTRUMENTAL,
                description="Backend compatible con modelos tipo UVR/MDX previsto para más adelante.",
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
