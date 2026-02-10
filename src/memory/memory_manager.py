import json
import os
import datetime
import asyncio
import logging
import re 
from typing import List, Dict

from src.brain.hardware_monitor import HardwareMonitor

logger = logging.getLogger("Amina.Memory")

class AsyncMemoryManager:
    def __init__(self, brain_client):
        self.brain = brain_client
        self.data_dir = os.path.join(os.path.dirname(__file__), '../../data')
        os.makedirs(self.data_dir, exist_ok=True)
        self.hardware = HardwareMonitor()
        
        # --- CONFIGURATION ---
        self.max_recent_turns = 10 
        self.archive_batch_size = 5
        self.retrieval_limit = 5       
        self.relevance_threshold = 0.35 

        self.current_user = "Ian" # Default
        self.guest_mode = False
        self.admin_mode = False
        
        # State containers
        self.visual_context = None 
        self.recent = []
        self.profile = {}
        
        # Load default user immediately
        self._refresh_paths()
        self._load_all_sync()

    def _refresh_paths(self):
        """Updates file paths based on current user."""
        # Standard files for the current user
        self.recent_file = os.path.join(self.data_dir, f"recent_{self.current_user}.json")
        self.profile_file = os.path.join(self.data_dir, f"profile_{self.current_user}.json")
        self.journal_file = os.path.join(self.data_dir, f"journal_{self.current_user}.json")

    async def switch_user(self, user_id: str):
        """Hot-swaps memory contexts without restarting."""
        logger.info(f"🧠 Switching memory context to: {user_id}")
        
        # 1. Save previous user state (if allowed)
        if not self.guest_mode:
            await self._save_async()
            
        # 2. Reset State
        self.current_user = user_id
        self.recent = []
        self.profile = {}
        self.guest_mode = (user_id == "Guest")
        self.admin_mode = (user_id == "Admin")
        
        # 3. Load New State
        if self.guest_mode:
            logger.info("👻 Guest Mode: Memory is ephemeral.")
            # Do NOT load from disk. Start fresh.
        else:
            self._refresh_paths()
            self._load_all_sync()
            
            # Admin Special: Pre-load merged profiles?
            # We handle Admin merging dynamically in get_context()

    def _load_all_sync(self):
        try:
            if os.path.exists(self.recent_file):
                with open(self.recent_file, "r") as f: self.recent = json.load(f)
            else: self.recent = []

            if os.path.exists(self.profile_file):
                with open(self.profile_file, "r") as f: self.profile = json.load(f)
            else: self.profile = {}
        except Exception as e:
            logger.error(f"Memory Load Error: {e}")

    def _sanitize_json(self, raw_str: str) -> str:
        try:
            clean = re.sub(r'```json|```', '', raw_str).strip()
            clean = re.sub(r',\s*([}\]])', r'\1', clean)
            return clean
        except Exception:
            return raw_str

    async def _save_async(self):
        # GUEST RULE: Never save to disk
        if self.guest_mode: return

        loop = asyncio.get_running_loop()
        r_data = self.recent.copy()
        p_data = self.profile.copy()
        r_path = self.recent_file
        p_path = self.profile_file
        
        def write_task():
            with open(r_path, "w") as f: json.dump(r_data, f, indent=2)
            with open(p_path, "w") as f: json.dump(p_data, f, indent=2)

        await loop.run_in_executor(None, write_task)

    async def _append_to_journal(self, entry: dict):
        if self.guest_mode: return

        loop = asyncio.get_running_loop()
        j_path = self.journal_file
        
        def append_task():
            with open(j_path, "a") as f:
                f.write(json.dumps(entry) + "\n")
        await loop.run_in_executor(None, append_task)

    # --- PUBLIC API ---

    async def update_visual_context(self, text):
        self.visual_context = text

    async def get_context(self, user_id: str, current_input: str = "") -> str:
        now = datetime.datetime.now()
        current_time_str = now.strftime("%A, %B %d, %Y at %I:%M %p")
        
        # --- 0. HARDWARE VITALS (NEW) ---
        # We grab this live every turn
        hw_stats = self.hardware.get_snapshot()

        # --- 1. PROFILE & FACTS ---
        if self.admin_mode:
            # ADMIN RULE: "Use both Ian + Maia's memory"
            facts = "=== 🛡️ ADMIN OMNISCIENCE ===\n"
            
            # Load Ian
            facts += "[Ian's Known Facts]\n"
            facts += await self._load_profile_text("Ian")
            
            # Load Maia
            facts += "\n[Maia's Known Facts]\n"
            facts += await self._load_profile_text("Maia")
        else:
            # Standard User
            facts = "\n".join([f"- {k}: {v}" for k, v in self.profile.items()])
        
        # --- 2. VISION HUD ---
        vision_block = ""
        if self.visual_context:
            vision_block = f"=== 👁️ LIVE SCREEN CONTEXT ===\n{self.visual_context}\n=============================="
        
        # --- 3. RECENT HISTORY ---
        recent_text = ""
        active_window = self.recent[-self.max_recent_turns:]
        for turn in active_window:
            try:
                ts = datetime.datetime.fromisoformat(turn['timestamp'])
                time_tag = ts.astimezone().strftime("%H:%M")
            except (ValueError, TypeError): time_tag = "Unknown"
            recent_text += f"[{time_tag}] User: {turn['user']}\n[{time_tag}] Amina: {turn['ai']}\n"

        # --- 4. JOURNAL SEARCH ---
        recalled_memories = ""
        if len(current_input.split()) > 3:
            if self.admin_mode:
                # Admin searches EVERYONE'S journals
                recalled_memories += await self._search_journal(current_input, override_user="Ian")
                recalled_memories += await self._search_journal(current_input, override_user="Maia")
            else:
                recalled_memories = await self._search_journal(current_input)

        return f"""
[CURRENT TIME] {current_time_str}
[USER: {self.current_user.upper()}]

[SYSTEM VITALS]
{hw_stats}

[KNOWN FACTS]
{facts}

{vision_block}

[RECALLED MEMORIES]
{recalled_memories}

[RECENT CONVERSATION]
{recent_text}
"""

    async def _load_profile_text(self, target_user):
        """Helper for Admin to peek at other profiles."""
        path = os.path.join(self.data_dir, f"profile_{target_user}.json")
        if not os.path.exists(path): return "(Empty)"
        try:
            loop = asyncio.get_running_loop()
            def _read_profile():
                with open(path, 'r') as f:
                    return json.load(f)
            data = await loop.run_in_executor(None, _read_profile)
            return "\n".join([f"- {k}: {v}" for k, v in data.items()])
        except Exception as e:
            logger.error(f"Error loading profile: {e}")
            return "(Error loading profile)"

    async def add_turn(self, user_id: str, user_text: str, ai_text: str):
        turn = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "user": user_text,
            "ai": ai_text
        }
        self.recent.append(turn)

        # Fact Extraction (Disabled for Guest)
        if len(user_text.split()) > 3 and not self.guest_mode:
            asyncio.create_task(self._extract_facts(user_id, user_text))

        # Archiving (Disabled for Guest)
        if len(self.recent) > 15 and not self.guest_mode: 
            chunk = self.recent[:self.archive_batch_size]
            self.recent = self.recent[self.archive_batch_size:]
            asyncio.create_task(self._archive_chunk(chunk))

        await self._save_async()

    async def _archive_chunk(self, turns: List[Dict]):
        if self.guest_mode: return
        try:
            text_block = json.dumps(turns)
            prompt = f"""
            Read this log. Write a short journal entry (1 sentence) from Amina's perspective.
            Record what {self.current_user} did/felt. Generate 3-5 tags.
            Input: {text_block}
            Output JSON: {{ "narrative": "...", "tags": ["tag1", "tag2"] }}
            """
            
            response = await self.brain.chat_text([{"role": "system", "content": prompt}])
            clean_json = self._sanitize_json(response)
            data = json.loads(clean_json)
            
            narrative = data.get("narrative", "")
            tags = data.get("tags", [])
            
            if narrative:
                entry = {
                    "date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "summary": narrative,
                    "tags": tags,
                    "embedding": None 
                }
                await self._append_to_journal(entry)
                logger.info(f"🧠 New Memory Archived: {entry['summary']}")
        except Exception as e:
            logger.warning(f"Archive skipped: {e}")

    async def _search_journal(self, query: str, override_user=None) -> str:
        # Determine which file to search
        target_file = self.journal_file
        if override_user:
            target_file = os.path.join(self.data_dir, f"journal_{override_user}.json")

        if not os.path.exists(target_file): return ""
        
        loop = asyncio.get_running_loop()
        
        def search_task():
            hits = []
            try:
                with open(target_file, "r") as f:
                    entries = [json.loads(line) for line in f]
                
                q_words = set(query.lower().split())
                if not q_words: return ""

                scored = []
                for entry in entries:
                    content = (entry.get("summary", "") + " " + " ".join(entry.get("tags", []))).lower()
                    matches = sum(1 for w in q_words if w in content)
                    score = matches / len(q_words)
                    
                    if score > self.relevance_threshold: 
                        scored.append((score, entry))
                
                scored.sort(key=lambda x: x[0], reverse=True)
                
                # Tag results with the user name if we are in Admin mode
                prefix = f"[{override_user}] " if override_user else ""
                
                for score, entry in scored[:self.retrieval_limit]:
                    hits.append(f"- {prefix}[{entry['date'][:10]}] {entry['summary']}") 
                    
            except Exception as e:
                logger.error(f"Search Error: {e}")
            return "\n".join(hits)

        return await loop.run_in_executor(None, search_task)

    async def _extract_facts(self, user_id: str, text: str):
        if self.guest_mode: return # Guests don't get profiles
        
        existing_keys = list(self.profile.keys())
        prompt = f"""
        Analyze this input: "{text}"
        Task: Update the User Profile with confirmed facts about {user_id}.
        Existing Keys: {existing_keys}
        Output JSON ONLY: {{ "Fact Name": "Value" }}
        If no facts, output {{}}.
        """
        response = await self.brain.chat_text([{"role": "system", "content": prompt}])
        try:
            clean_json = self._sanitize_json(response)
            new_facts = json.loads(clean_json)
            valid = {}
            for k, v in new_facts.items():
                if not v: continue
                # (Bad word filter omitted for brevity, assumed from previous step)
                valid[k] = v
            
            if valid:
                self.profile.update(valid)
                logger.info(f"📝 Profile Update: {valid}")
                await self._save_async()
        except Exception as e:
            logger.debug(f"Fact extraction failed: {e}")

    async def _get_embedding(self, text): return None