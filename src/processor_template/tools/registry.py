"""Tool registry — maps partners to their available tools.

Mỗi module partner gọi ``registry.register(...)`` khi import routes.
Endpoint ``POST /partners/tools`` trả danh sách tool theo ``partner_code``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["tools"])


class ToolType(str, Enum):
    FILE_PROCESSING = "file_processing"
    FILE_DELETE = "file_delete"
    FILE_EXPORT = "file_export"


class ArgType(str, Enum):
    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    DATETIME = "datetime"
    SELECT = "select"


@dataclass
class ArgDefine:
    arg_name: str
    arg_type: ArgType
    description: str
    required: bool = True
    options: list[str] = field(default_factory=list)
    default_value: Union[str, int, float, bool, None] = None


@dataclass
class ToolDefinition:
    name: str
    description: str
    tool_type: ToolType = ToolType.FILE_PROCESSING
    args: list[ArgDefine] = field(default_factory=list)
    partner_code: Optional[str] = None
    supported_extensions: list[str] = field(default_factory=list)
    on_delete_action: Optional[str] = None


class ToolRegistry:
    _instance: Optional[ToolRegistry] = None

    def __init__(self) -> None:
        self._tools: list[ToolDefinition] = []
        self._names: set[str] = set()

    @classmethod
    def get(cls) -> ToolRegistry:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register(
        self,
        name: str,
        description: str,
        tool_type: ToolType = ToolType.FILE_PROCESSING,
        args: list[ArgDefine] | None = None,
        partner_code: Optional[str] = None,
        supported_extensions: list[str] | None = None,
        on_delete_action: Optional[str] = None,
    ) -> None:
        if name in self._names:
            raise ValueError(f"Duplicate tool registration: {name}")
        self._names.add(name)
        self._tools.append(
            ToolDefinition(
                name=name,
                description=description,
                tool_type=tool_type,
                args=args or [],
                partner_code=partner_code,
                supported_extensions=supported_extensions or [],
                on_delete_action=on_delete_action,
            )
        )

    def get_tools_for_partner(self, partner_code: str) -> list[ToolDefinition]:
        return [tool for tool in self._tools if tool.partner_code == partner_code]

    def all_tools(self) -> list[ToolDefinition]:
        return list(self._tools)


registry: ToolRegistry = ToolRegistry.get()


class GetPartnerToolsRequest(BaseModel):
    partner_code: str
    partner_id: Optional[str] = None


@router.post(
    "/partners/tools",
    operation_id="get_partner_tools",
    summary="Get tools for a partner",
)
def get_partner_tools(body: GetPartnerToolsRequest) -> dict:
    tools = registry.get_tools_for_partner(body.partner_code)
    return {
        "partner_code": body.partner_code,
        "partner_id": body.partner_id,
        "tools": [
            {
                "name": tool.name,
                "description": tool.description,
                "type": tool.tool_type,
                "args": [
                    {
                        "arg_name": arg.arg_name,
                        "arg_type": arg.arg_type,
                        "description": arg.description,
                        "required": arg.required,
                        "options": arg.options,
                        "default_value": arg.default_value,
                    }
                    for arg in tool.args
                ],
                "on_delete_action": tool.on_delete_action,
                "supported_extensions": tool.supported_extensions,
            }
            for tool in tools
        ],
    }
