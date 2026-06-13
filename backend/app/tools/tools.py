from typing import Callable, Dict, Any, Optional, Union

# tools.py
class Tool:
    def __init__(
        self,
        name: str,
        description: str,
        # parameters: Dict[str, Any],
        input_schema: Dict[str, Any],
        execute: Callable[[Dict[str, Any]], Any],
        instruction: Union[str, Callable[[str], str]] = "Summarize the data in a human friendly way.",
        example: Optional[str] = None,
        format_output: Optional[Callable[[Any], str]] = None
    ):
        self.name = name
        self.description = description
        # self.parameters = parameters
        self.input_schema = input_schema
        self.execute = execute
        self.instruction = instruction
        self.example = example
        self.format_output = format_output

    def get_instruction(self, user_query: str = "") -> str:
        if callable(self.instruction):
            return self.instruction(user_query)
        return self.instruction

    def get_formatted_output(self, result: Any) -> str:
        if self.format_output:
            return self.format_output(result)
        return str(result)