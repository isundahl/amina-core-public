"""Chat & command routes — extracted from server.py."""

import logging

from fastapi import APIRouter, Request

import src.interface.server as _srv

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/api/command")
async def api_handle_command(request: Request):
    data = await request.json()
    command = data.get("command")
    user = _srv._get_request_user(request)
    if command and _srv._input_queue:
        await _srv._input_queue.put((f"System Override: {command}", "text", user))
        return {"status": "queued", "command": command}
    return {"status": "error", "message": "Queue not linked"}


@router.post("/api/chat")
async def api_chat(request: Request):
    data = await request.json()
    text = data.get("text", "").strip()
    user = _srv._get_request_user(request)
    if text and _srv._input_queue:
        await _srv._input_queue.put((text, "text", user))
        return {"status": "queued", "text": text}
    return {"status": "error", "message": "Queue not linked or empty text"}


# --- CHATS API ---

@router.get("/api/chats")
async def api_list_chats(request: Request):
    """List all chats for the current user."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    return {"chats": mem.list_chats(), "active": mem.get_active_chat_id()}


@router.post("/api/chats")
async def api_create_chat(request: Request):
    """Create a new chat. Body: {"title": "..."}"""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    data = await request.json()
    title = data.get("title", "New Chat").strip() or "New Chat"
    chat = await mem.create_chat(title)
    return {"chat": chat}


@router.post("/api/chats/{chat_id}/switch")
async def api_switch_chat(chat_id: str, request: Request):
    """Switch to a different chat."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    await mem.switch_chat(chat_id)
    return {"status": "switched", "active": chat_id}


@router.delete("/api/chats/{chat_id}")
async def api_delete_chat(chat_id: str, request: Request):
    """Delete a chat. Cannot delete the last remaining chat."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    ok = await mem.delete_chat(chat_id)
    if not ok:
        return {"error": "Cannot delete the last chat"}
    return {"status": "deleted", "active": mem.get_active_chat_id()}


@router.get("/api/chats/{chat_id}/history")
async def api_chat_history(chat_id: str, request: Request):
    """Get the conversation history (recent turns) for a specific chat."""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    messages = mem.get_chat_history(chat_id)
    return {"messages": messages}


@router.put("/api/chats/{chat_id}")
async def api_rename_chat(chat_id: str, request: Request):
    """Rename a chat. Body: {"title": "..."}"""
    user = _srv._get_request_user(request)
    if not user:
        return {"error": "Not logged in"}
    mem = _srv._deps.get("memory") if _srv._deps else None
    if not mem:
        return {"error": "Memory not available"}
    data = await request.json()
    title = data.get("title", "").strip()
    if not title:
        return {"error": "Title required"}
    ok = await mem.rename_chat(chat_id, title)
    if not ok:
        return {"error": "Chat not found"}
    return {"status": "renamed"}
