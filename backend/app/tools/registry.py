import inspect
import logging
from typing import Dict, Any, List, Optional, Callable
from pydantic import BaseModel, Field

logger = logging.getLogger("vivasayi.tools.registry")


class MissingParameterError(Exception):
    def __init__(self, param_name: str, prompt_ta: str, prompt_en: str):
        super().__init__(f"Missing required parameter: {param_name}")
        self.param_name = param_name
        self.prompt_ta = prompt_ta
        self.prompt_en = prompt_en


class ConfirmationRequiredException(Exception):
    def __init__(self, tool_name: str, arguments: Dict[str, Any], summary_ta: str, summary_en: str):
        super().__init__(f"Confirmation required before executing {tool_name}")
        self.tool_name = tool_name
        self.arguments = arguments
        self.summary_ta = summary_ta
        self.summary_en = summary_en


class ParameterSchema(BaseModel):
    name: str
    type: str = "string"  # string, number, integer, boolean
    description: str = ""
    required: bool = True
    default: Optional[Any] = None
    enum: Optional[List[Any]] = None
    clarification_prompt_ta: Optional[str] = None
    clarification_prompt_en: Optional[str] = None


class ToolDefinition:
    def __init__(
        self,
        name: str,
        category: str,
        description: str,
        parameters: List[ParameterSchema],
        handler: Callable,
        ui_card_type: str,
        requires_confirmation: bool = False,
    ):
        self.name = name
        self.category = category
        self.description = description
        self.parameters = parameters
        self.handler = handler
        self.ui_card_type = ui_card_type
        self.requires_confirmation = requires_confirmation

    def to_json_schema(self) -> Dict[str, Any]:
        """Convert parameter schemas into standard JSON schema for LLM function definition."""
        properties = {}
        required = []
        for p in self.parameters:
            prop: Dict[str, Any] = {"type": p.type, "description": p.description}
            if p.enum:
                prop["enum"] = p.enum
            if p.default is not None:
                prop["default"] = p.default
            properties[p.name] = prop
            if p.required:
                required.append(p.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }


class ToolExecutionResult(BaseModel):
    tool_name: str
    category: str
    success: bool
    status: str  # "success", "needs_clarification", "needs_confirmation", "error"
    data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    spoken_text_ta: Optional[str] = None
    spoken_text_en: Optional[str] = None
    ui_card: Optional[Dict[str, Any]] = None
    pending_action: Optional[Dict[str, Any]] = None


class ToolRegistry:
    def __init__(self):
        self._tools: Dict[str, ToolDefinition] = {}

    def register(
        self,
        name: str,
        category: str,
        description: str,
        parameters: List[ParameterSchema],
        handler: Callable,
        ui_card_type: str,
        requires_confirmation: bool = False,
    ) -> None:
        """Register a validated backend tool with strict parameter schemas."""
        tool = ToolDefinition(
            name=name,
            category=category,
            description=description,
            parameters=parameters,
            handler=handler,
            ui_card_type=ui_card_type,
            requires_confirmation=requires_confirmation,
        )
        self._tools[name] = tool
        logger.info(f"Registered tool: {name} [{category}] (confirmation={requires_confirmation})")

    def get_tool(self, name: str) -> Optional[ToolDefinition]:
        return self._tools.get(name)

    def get_all_tools(self) -> List[ToolDefinition]:
        return list(self._tools.values())

    def get_llm_tools_schema(self) -> List[Dict[str, Any]]:
        """Return function definitions for all tools formatted for LLM consumption."""
        return [tool.to_json_schema() for tool in self._tools.values()]

    async def execute(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        confirmed: bool = False,
        language: str = "en",
    ) -> ToolExecutionResult:
        """
        Validate inputs against parameter schema, enforce confirmation gates on financial mutations,
        and execute the real backend tool. NEVER lets the LLM invent or execute tool results.
        """
        tool = self.get_tool(tool_name)
        if not tool:
            err_msg = f"Unknown tool: '{tool_name}'"
            logger.error(err_msg)
            return ToolExecutionResult(
                tool_name=tool_name,
                category="system",
                success=False,
                status="error",
                error=err_msg,
                spoken_text_en=f"Sorry, I could not find a tool for {tool_name}.",
                spoken_text_ta="மன்னிக்கவும், அந்த சேவை கிடைக்கவில்லை.",
            )

        # 1. Parameter validation & coercion against strict schema
        validated_args = {}
        for param in tool.parameters:
            val = arguments.get(param.name)
            if val is None or val == "":
                if param.required:
                    # Missing required parameter -> Spoken clarification!
                    ta_prompt = param.clarification_prompt_ta or f"{param.name} பற்றிய விவரம் தேவை."
                    en_prompt = param.clarification_prompt_en or f"Please specify the {param.name}."
                    logger.info(f"Tool '{tool_name}' missing required parameter '{param.name}'")
                    return ToolExecutionResult(
                        tool_name=tool_name,
                        category=tool.category,
                        success=False,
                        status="needs_clarification",
                        error=f"Missing required parameter '{param.name}'",
                        spoken_text_ta=ta_prompt,
                        spoken_text_en=en_prompt,
                        ui_card={
                            "type": "clarification",
                            "title": "விளக்கம் தேவை (Clarification Needed)",
                            "badge": tool.category.upper(),
                            "data": {
                                "missing_parameter": param.name,
                                "prompt": ta_prompt if language == "ta" else en_prompt,
                            },
                        },
                    )
                else:
                    val = param.default

            # Type conversion/coercion
            try:
                if param.type in ("number", "float") and val is not None:
                    val = float(val)
                elif param.type in ("integer", "int") and val is not None:
                    val = int(val)
                elif param.type == "string" and val is not None:
                    val = str(val).strip()
                elif param.type == "boolean" and val is not None:
                    if isinstance(val, str):
                        val = val.lower() in ("true", "yes", "1", "ஆம்", "சரி")
                    else:
                        val = bool(val)
            except (ValueError, TypeError) as conv_err:
                logger.warning(f"Type conversion failed for {param.name}={val}: {conv_err}")
                return ToolExecutionResult(
                    tool_name=tool_name,
                    category=tool.category,
                    success=False,
                    status="error",
                    error=f"Invalid value for {param.name}: {val}",
                    spoken_text_ta=f"{param.name} தவறான வடிவம்.",
                    spoken_text_en=f"Invalid format for {param.name}.",
                )

            validated_args[param.name] = val

        # 2. Confirmation Gate for Financial Writes, Corrections, and Deletions
        if tool.requires_confirmation and not confirmed:
            logger.info(f"Tool '{tool_name}' requires confirmation before execution.")
            # Build a short action-specific summary. No mutation can occur until
            # the farmer explicitly confirms the pending action.
            amount = validated_args.get("amount") or validated_args.get("payment_amount") or 0
            tx_type = validated_args.get("tx_type", "expense")
            crop = validated_args.get("crop", "")
            quantity = validated_args.get("quantity", "")

            type_ta = "விற்பனை" if tx_type == "sale" else "செலவு"
            type_en = "sale" if tx_type == "sale" else "expense"
            crop_str = f" ({crop})" if crop else ""
            qty_str = f" {quantity}" if quantity else ""

            if tool_name in ("correct_expense", "correct_sale"):
                target = validated_args.get("item_match") or validated_args.get("buyer_match") or validated_args.get("crop_match") or "the latest matching record"
                summary_ta = f"{target} பதிவை திருத்தவா? உறுதிப்படுத்த 'ஆம்' அல்லது ரத்து செய்ய 'வேண்டாம்' என்று சொல்லுங்கள்."
                summary_en = f"Shall I correct {target}? Say 'yes' to confirm or 'cancel'."
            elif tool_name == "delete_expense":
                target = validated_args.get("item_match") or validated_args.get("expense_id") or "the latest expense"
                summary_ta = f"{target} செலவுப் பதிவை நீக்கவா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
                summary_en = f"Shall I delete {target}? Say 'yes' to confirm or 'cancel'."
            elif tool_name == "record_sale_payment":
                summary_ta = f"₹{int(amount):,} விற்பனைப் பணத்தை பதிவு செய்யவா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
                summary_en = f"Shall I record the sale payment of ₹{int(amount):,}? Say 'yes' or 'cancel'."
            else:
                summary_ta = f"உறுதிப்படுத்தல்: ₹{int(amount):,}{qty_str}{crop_str} {type_ta} என பதிவு செய்யட்டுமா? 'ஆம்' அல்லது 'வேண்டாம்' என்று சொல்லுங்கள்."
                summary_en = f"Confirming: Record {type_en} of ₹{int(amount):,}{qty_str}{crop_str}. Shall I save this? Say 'yes' or 'cancel'."

            return ToolExecutionResult(
                tool_name=tool_name,
                category=tool.category,
                success=True,
                status="needs_confirmation",
                spoken_text_ta=summary_ta,
                spoken_text_en=summary_en,
                pending_action={
                    "tool_name": tool_name,
                    "arguments": validated_args,
                    "summary_ta": summary_ta,
                    "summary_en": summary_en,
                },
                ui_card={
                    "type": "confirmation_request",
                    "title": "செயலை உறுதிப்படுத்தவும் (Confirm Action)",
                    "badge": "CONFIRMATION REQUIRED",
                    "data": {
                        "type": tx_type,
                        "amount": amount,
                        "crop": crop,
                        "quantity": quantity,
                        "notes": validated_args.get("notes", ""),
                        "tool_name": tool_name,
                    },
                },
            )

        # 3. Real Tool Execution
        if "confirmed" in validated_args and confirmed:
            validated_args["confirmed"] = True
        try:
            logger.info(f"Executing tool '{tool_name}' with arguments: {validated_args}")
            if inspect.iscoroutinefunction(tool.handler):
                result_payload = await tool.handler(**validated_args)
            else:
                result_payload = tool.handler(**validated_args)

            # Ensure tool returned a proper payload
            if isinstance(result_payload, ToolExecutionResult):
                return result_payload

            # Build UI card from returned dict
            ui_card = {
                "type": tool.ui_card_type,
                "title": result_payload.get("card_title", tool.description),
                "badge": result_payload.get("card_badge", tool.category.upper()),
                "data": result_payload.get("card_data", result_payload),
            }

            return ToolExecutionResult(
                tool_name=tool_name,
                category=tool.category,
                success=True,
                status="success",
                data=result_payload,
                spoken_text_ta=result_payload.get("spoken_text_ta"),
                spoken_text_en=result_payload.get("spoken_text_en"),
                ui_card=ui_card,
            )

        except Exception as exec_err:
            logger.error(f"Error executing tool '{tool_name}': {exec_err}", exc_info=True)
            return ToolExecutionResult(
                tool_name=tool_name,
                category=tool.category,
                success=False,
                status="error",
                error=str(exec_err),
                spoken_text_ta="மன்னிக்கவும், தகவல் பெறுவதில் பிழை ஏற்பட்டது. பின்னர் முயற்சிக்கவும்.",
                spoken_text_en="Sorry, an error occurred while processing the request. Please try again.",
                ui_card={
                    "type": "error",
                    "title": "பிழை (Error)",
                    "badge": "TOOL ERROR",
                    "data": {"message": "An internal error occurred while executing this tool."},
                },
            )


# Global registry instance
registry = ToolRegistry()
