from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Iterable


@dataclass(slots=True)
class ToolDefinition:
    """
    Definición ligera de una herramienta interna.

    No crea UI por sí sola todavía. Sirve como registro central para saber qué
    herramientas existen, en qué orden aparecen y qué capacidades tendrán.
    """

    tool_id: str
    name: str
    description: str
    category: str = "general"
    enabled: bool = True
    priority: int = 100
    tags: tuple[str, ...] = field(default_factory=tuple)
    factory: Callable | None = None


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, definition: ToolDefinition):
        if not definition.tool_id:
            raise ValueError("tool_id vacío")
        self._tools[definition.tool_id] = definition

    def unregister(self, tool_id: str):
        self._tools.pop(tool_id, None)

    def get(self, tool_id: str) -> ToolDefinition | None:
        return self._tools.get(tool_id)

    def all(self, include_disabled: bool = False) -> list[ToolDefinition]:
        values: Iterable[ToolDefinition] = self._tools.values()
        if not include_disabled:
            values = [tool for tool in values if tool.enabled]
        return sorted(values, key=lambda tool: (tool.priority, tool.name.lower()))

    def ids(self, include_disabled: bool = False) -> list[str]:
        return [tool.tool_id for tool in self.all(include_disabled=include_disabled)]

    def count(self, include_disabled: bool = False) -> int:
        return len(self.all(include_disabled=include_disabled))
