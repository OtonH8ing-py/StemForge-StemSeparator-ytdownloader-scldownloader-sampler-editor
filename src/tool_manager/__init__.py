"""
Tool Manager de FastSamplerDownloaderEditor.

Capa base para registrar herramientas internas de la app sin acoplarlas todas
a main_window.py.

De momento no cambia comportamiento; solo deja preparada la arquitectura para:
- editor de pista;
- separador de stems;
- analizador musical;
- mezclador/exportador futuro.
"""
from .tool_registry import ToolDefinition, ToolRegistry
from .default_tools import build_default_tool_registry

__all__ = ["ToolDefinition", "ToolRegistry", "build_default_tool_registry"]
