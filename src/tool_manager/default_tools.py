from __future__ import annotations

from .tool_registry import ToolDefinition, ToolRegistry


def build_default_tool_registry() -> ToolRegistry:
    """
    Registro inicial de herramientas.

    Nota:
    Esto no cambia todavía la UI. Es una base para que próximas versiones puedan
    construir paneles/herramientas desde el registro en vez de cablearlo todo en
    main_window.py.
    """
    registry = ToolRegistry()

    registry.register(
        ToolDefinition(
            tool_id="track_editor",
            name="Editar pista",
            description="Recorta, previsualiza y exporta fragmentos de audio.",
            category="audio",
            priority=10,
            tags=("editor", "recorte", "export"),
        )
    )

    registry.register(
        ToolDefinition(
            tool_id="music_analyzer",
            name="Analizador musical",
            description="Calcula BPM, tonalidad y Camelot con caché.",
            category="analysis",
            priority=20,
            tags=("bpm", "key", "camelot"),
        )
    )

    registry.register(
        ToolDefinition(
            tool_id="stem_separator",
            name="Separador de stems",
            description="Base reservada para separación de voz/instrumental/stems.",
            category="audio",
            enabled=False,
            priority=30,
            tags=("stems", "voice", "instrumental"),
        )
    )

    registry.register(
        ToolDefinition(
            tool_id="mixer",
            name="Mezclador",
            description="Base reservada para mezcla/exportación multipista.",
            category="audio",
            enabled=False,
            priority=40,
            tags=("mixer", "multitrack", "export"),
        )
    )

    return registry
