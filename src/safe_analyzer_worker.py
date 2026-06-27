import json
import sys
import traceback

from .analyzer import AudioAnalyzer


def main(file_path: str | None = None) -> int:
    """
    Worker de análisis ejecutado en proceso separado.

    IMPORTANTE v33.5:
    En PyInstaller el proceso se arranca como:
        DescargadorLocal.exe --analyze-audio-worker "archivo"
    Por eso aceptamos file_path directo o lo resolvemos desde sys.argv.
    """
    if file_path is None:
        if len(sys.argv) >= 3 and sys.argv[1] == "--analyze-audio-worker":
            file_path = sys.argv[2]
        elif len(sys.argv) >= 2:
            file_path = sys.argv[1]

    if not file_path:
        print(json.dumps({"ok": False, "error": "No se ha recibido archivo."}, ensure_ascii=False))
        return 2

    try:
        result = AudioAnalyzer().analyze_audio_detailed(file_path)
        print(json.dumps({
            "ok": True,
            "bpm": result["bpm"],
            "key": result["key"],
            "camelot": result["camelot"],
            "beat_count": result["beat_count"],
            "confidence": result["confidence"],
        }, ensure_ascii=False))
        return 0
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({
            "ok": False,
            "error": str(exc),
        }, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
