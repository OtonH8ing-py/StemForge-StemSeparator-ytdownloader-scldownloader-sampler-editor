def get_friendly_error(error: Exception | str) -> tuple[str, str]:
    error_text = str(error)
    error_lower = error_text.lower()

    if "drm" in error_lower or "protected" in error_lower:
        return (
            "Contenido protegido",
            "Este contenido parece estar protegido con DRM o restringido.\n\n"
            "No se puede descargar desde la app.\n"
            "Prueba con otro enlace público, propio, libre o con descarga permitida."
        )

    if "unsupported url" in error_lower:
        return (
            "URL no soportada",
            "La URL no parece estar soportada por el descargador."
        )

    if "ffmpeg" in error_lower:
        return (
            "Error con FFmpeg",
            "Parece que FFmpeg no está instalado o no está en el PATH.\n\n"
            "Comprueba en PowerShell:\n\nffmpeg -version"
        )

    if "requested format is not available" in error_lower:
        return (
            "Formato no disponible",
            "Ese formato no está disponible para este enlace.\n\n"
            "Prueba con 'Mejor audio original' o con MP3 320."
        )

    return (
        "Error",
        f"Error en la descarga:\n\n{error_text}"
    )
