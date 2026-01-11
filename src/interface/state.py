from dataclasses import dataclass
from threading import Lock

@dataclass
class RuntimeState:
    enabled: bool = True
    mic_source: str = "pc"   # "pc" or "phone"
    talkative: float = 0.45  # 0..1

_lock = Lock()
_state = RuntimeState()

def get_state() -> RuntimeState:
    with _lock:
        return RuntimeState(**_state.__dict__)

def update_state(**kwargs) -> None:
    with _lock:
        for k, v in kwargs.items():
            if hasattr(_state, k):
                setattr(_state, k, v)
