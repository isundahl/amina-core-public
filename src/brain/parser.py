import re
from dataclasses import dataclass

@dataclass
class AgentAction:
    whisper: str = ""
    tool_name: str = None
    tool_args: dict = None
    priority: int = 0

def parse_llm_output(text: str) -> AgentAction:
    """
    Parses XML-style blocks:
    <ACTION>
    WHISPER: Hello sir.
    TOOL: schedule_event
    ARGS: {"time": "...", "subject": "..."}
    </ACTION>
    """
    import json
    
    # Defaults
    action = AgentAction()
    
    # Regex to find the block
    match = re.search(r"<ACTION>(.*?)</ACTION>", text, re.DOTALL | re.IGNORECASE)
    if not match:
        # Fallback: Treat the whole text as a whisper if no tags found
        action.whisper = text
        return action

    content = match.group(1).strip()
    
    # Simple line parsing
    for line in content.split('\n'):
        if ":" in line:
            key, val = line.split(":", 1)
            key = key.strip().upper()
            val = val.strip()
            
            if key == "WHISPER":
                action.whisper = val
            elif key == "TOOL":
                action.tool_name = val if val.lower() != "none" else None
            elif key == "ARGS":
                try:
                    action.tool_args = json.loads(val)
                except:
                    print(f"⚠️ Failed to parse ARGS JSON: {val}")
    
    return action