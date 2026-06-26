"""
Stem Separator foundation.

v36.0:
- Arquitectura propia de FSDLE.
- UI experimental.
- Backend mock para probar flujo sin instalar PyTorch/modelos.
- Preparado para Demucs y UVR/MDX en siguientes versiones.
"""
from .stem_models import StemMode, StemModelDefinition, StemModelRegistry
from .stem_service import StemService, StemJobRequest, StemJobResult

__all__ = [
    "StemMode",
    "StemModelDefinition",
    "StemModelRegistry",
    "StemService",
    "StemJobRequest",
    "StemJobResult",
]
