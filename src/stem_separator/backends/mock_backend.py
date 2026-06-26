from __future__ import annotations

import time

from ...task_manager import TaskJob
from ..stem_models import StemMode
from ..stem_service_types import StemJobRequestProtocol


class MockStemBackend:
    """
    Backend de prueba.

    No separa audio. Solo simula progreso para validar UI + TaskManager + flujo.
    """

    def separate(self, job: TaskJob, request: StemJobRequestProtocol):
        steps = [
            (10, "Preparando audio"),
            (25, "Cargando backend"),
            (45, "Analizando mezcla"),
            (65, "Separando fuentes"),
            (85, "Preparando salida"),
            (100, "Finalizado"),
        ]

        for progress, message in steps:
            if job.should_cancel():
                return None
            job.set_progress(progress, message)
            time.sleep(0.25)

        if request.mode == StemMode.VOCAL_INSTRUMENTAL:
            stems = ["vocals", "instrumental"]
        else:
            stems = ["vocals", "drums", "bass", "other"]

        from ..stem_service import StemService
        return StemService.write_manifest(request, stems)
