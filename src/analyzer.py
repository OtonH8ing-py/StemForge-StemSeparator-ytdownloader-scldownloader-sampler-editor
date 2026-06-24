import numpy as np
import librosa


class AudioAnalyzer:
    """
    Estima BPM, tonalidad y Camelot.
    Nota: son estimaciones, no sustituyen a un análisis dedicado tipo Mixed In Key/Rekordbox.
    """

    def analyze_audio(self, file_path: str) -> tuple[float, str, str]:
        y, sr = librosa.load(
            file_path,
            sr=22050,
            mono=True,
            offset=0,
            duration=60
        )

        if y is None or len(y) == 0:
            raise ValueError("No se pudo leer audio del archivo.")

        bpm = self.estimate_bpm(y, sr)
        key_name, camelot = self.estimate_key(y, sr)

        return bpm, key_name, camelot

    @staticmethod
    def estimate_bpm(y, sr) -> float:
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)

        if isinstance(tempo, np.ndarray):
            tempo = float(tempo[0])
        else:
            tempo = float(tempo)

        while tempo < 80:
            tempo *= 2

        while tempo > 220:
            tempo /= 2

        return round(tempo, 1)

    def estimate_key(self, y, sr) -> tuple[str, str]:
        chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=2048)
        chroma_mean = np.mean(chroma, axis=1)

        major_profile = np.array([
            6.35, 2.23, 3.48, 2.33,
            4.38, 4.09, 2.52, 5.19,
            2.39, 3.66, 2.29, 2.88
        ])

        minor_profile = np.array([
            6.33, 2.68, 3.52, 5.38,
            2.60, 3.53, 2.54, 4.75,
            3.98, 2.69, 3.34, 3.17
        ])

        notes = [
            "C", "C#", "D", "D#",
            "E", "F", "F#", "G",
            "G#", "A", "A#", "B"
        ]

        best_score = -999999
        best_key = None
        best_mode = None

        for i in range(12):
            major_score = np.corrcoef(
                chroma_mean,
                np.roll(major_profile, i)
            )[0, 1]

            minor_score = np.corrcoef(
                chroma_mean,
                np.roll(minor_profile, i)
            )[0, 1]

            if major_score > best_score:
                best_score = major_score
                best_key = notes[i]
                best_mode = "major"

            if minor_score > best_score:
                best_score = minor_score
                best_key = notes[i]
                best_mode = "minor"

        key_name = f"{best_key} {best_mode}"
        camelot = self.key_to_camelot(best_key, best_mode)

        return key_name, camelot

    @staticmethod
    def key_to_camelot(key: str, mode: str) -> str:
        camelot_map = {
            "C major": "8B",
            "G major": "9B",
            "D major": "10B",
            "A major": "11B",
            "E major": "12B",
            "B major": "1B",
            "F# major": "2B",
            "C# major": "3B",
            "G# major": "4B",
            "D# major": "5B",
            "A# major": "6B",
            "F major": "7B",

            "A minor": "8A",
            "E minor": "9A",
            "B minor": "10A",
            "F# minor": "11A",
            "C# minor": "12A",
            "G# minor": "1A",
            "D# minor": "2A",
            "A# minor": "3A",
            "F minor": "4A",
            "C minor": "5A",
            "G minor": "6A",
            "D minor": "7A",
        }

        return camelot_map.get(f"{key} {mode}", "—")
