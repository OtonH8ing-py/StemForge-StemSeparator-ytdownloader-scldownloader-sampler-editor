from __future__ import annotations

import librosa
import numpy as np


def build_waveform_values(audio_path: str, bars: int = 260, sample_rate: int = 8000) -> list[float]:
    """
    Genera una waveform ligera para dibujar en el editor.

    Importante:
    - No depende de CustomTkinter ni de Tk.
    - Se puede mover a worker/proceso en el futuro.
    - Devuelve valores normalizados 0..1.
    """
    try:
        y, _sr = librosa.load(audio_path, sr=sample_rate, mono=True)

        if y.size == 0:
            return []

        chunks = np.array_split(np.abs(y), bars)
        values: list[float] = []

        for chunk in chunks:
            if chunk.size == 0:
                values.append(0.0)
            else:
                values.append(float(np.sqrt(np.mean(chunk ** 2))))

        max_value = max(values) if values else 0.0

        if max_value <= 0:
            return [0.0 for _ in values]

        return [v / max_value for v in values]

    except Exception:
        return []
