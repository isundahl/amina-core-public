import json
import os
import datetime
import asyncio
import logging
from typing import List, Dict

logger = logging.getLogger("Amina.Memory")

class AsyncMemoryManager:
    def __init__(self, brain_client):
        self.brain = brain_client
        self.data_dir = os.path.join(os.path.dirname(__file__), '../../data')
        os.makedirs(self.data_dir, exist_ok=True)
        
        self.recent_file = os.path.join(self.data_dir, "recent.json")
        self.profile_file = os.path.join(self.data_dir, "profile.json")
        self.journal_file = os.path.join(self.data_dir, "journal.json")
        
        self.max_recent_turns = 10 
        self.archive_batch_size = 5

        self.recent = []
        self.profile = {}
        self._load_all_sync()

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

    async def _save_async(self):
        loop = asyncio.get_running_loop()
        r_data = self.recent.copy()
        p_data = self.profile.copy()
        
        def write_task():
            with open(self.recent_file, "w") as f: json.dump(r_data, f, indent=2)
            with open(self.profile_file, "w") as f: json.dump(p_data, f, indent=2)

        await loop.run_in_executor(None, write_task)

    async def _append_to_journal(self, entry: dict):
        loop = asyncio.get_running_loop()
        def append_task():
            with open(self.journal_file, "a") as f:
                f.write(json.dumps(entry) + "\n")
        await loop.run_in_executor(None, append_task)

    async def get_context(self, user_id: str, current_input: str = "") -> str:
        # 1. Profile (The "Hard" Facts)
        facts = "\n".join([f"- {k}: {v}" for k, v in self.profile.items()])
        
        # 2. Recent (The Flow)
        recent_text = ""
        for turn in self.recent:
            recent_text += f"User: {turn['user']}\nAmina: {turn['ai']}\n"

        # 3. Journal (The "Soft" Memories)
        # We search if the input is long enough to contain concepts
        recalled_memories = ""
        if len(current_input) > 5:
            recalled_memories = await self._search_journal(current_input)

        return f"""
[KNOWN FACTS]
{facts}

[RECALLED MEMORIES]
{recalled_memories}

[RECENT CONVERSATION]
{recent_text}
"""

    async def add_turn(self, user_id: str, user_text: str, ai_text: str):
        turn = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "user": user_text,
            "ai": ai_text
        }
        self.recent.append(turn)

        # 1. Aggressive Fact Extraction (No keyword gate)
        # If the user says something substantial (> 4 words), we check for facts.
        if len(user_text.split()) > 4:
            asyncio.create_task(self._extract_facts(user_id, user_text))

        # 2. Journaling
        if len(self.recent) > self.max_recent_turns:
            chunk_to_archive = self.recent[:self.archive_batch_size]
            self.recent = self.recent[self.archive_batch_size:]
            asyncio.create_task(self._archive_chunk(chunk_to_archive))

        await self._save_async()

    async def _archive_chunk(self, turns: List[Dict]):
        """
        Compresses turns into a Narrative Memory.
        This captures 'tone' and 'emotion' better than a summary.
        """
        text_block = json.dumps(turns)
        
        # PROMPT UPGRADE: First-person narrative
        prompt = f"""
        Read this conversation log. Write a short journal entry (1-2 sentences) from Amina's perspective.
        Record what Ian (the user) did, felt, or asked for. 
        Also generate 3-5 associative tags (concepts, not just words).
        
        Input Log: {text_block}
        
        Output JSON: {{ "narrative": "...", "tags": ["tag1", "tag2"] }}
        """
        
        response = await self.brain.chat([{"role": "system", "content": prompt}], json_mode=True)
        
        try:
            data = json.loads(response)
            entry = {
                "date": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "summary": data.get("narrative", ""), # Narrative goes here
                "tags": data.get("tags", [])
            }
            await self._append_to_journal(entry)
            logger.info(f"?? New Memory: {entry['summary']}")
        except:
            pass

    async def _search_journal(self, query: str) -> str:
        """
        Searches journal for concept matches.
        """
        if not os.path.exists(self.journal_file): return ""
        
        loop = asyncio.get_running_loop()
        
        # 1. Expand query with concept associations (simple synonym logic could go here)
        # For now, we trust the LLM's "tags" in the journal to bridge the gap.
        
        def search_task():
            hits = []
            query_words = set(query.lower().split())
            try:
                with open(self.journal_file, "r") as f:
                    # Read latest first
                    lines = f.readlines()
                    for line in reversed(lines):
                        if len(hits) >= 3: break
                        entry = json.loads(line)
                        
                        # Match against tags (Concepts) AND narrative (Text)
                        content = (entry.get("summary", "") + " " + " ".join(entry.get("tags", []))).lower()
                        
                        # Simple overlap score
                        score = sum(1 for w in query_words if w in content and len(w) > 3)
                        
                        if score >= 1:
                            hits.append(f"- [{entry['date'][:10]}] {entry['summary']}")
            except Exception:
                pass
            return "\n".join(hits)

        return await loop.run_in_executor(None, search_task)

    async def _extract_facts(self, user_id: str, text: str):
        # 1. Get the list of things we already know
        existing_keys = list(self.profile.keys())
        
        # 2. PROMPT UPGRADE: Conflict Resolution
        prompt = f"""
        Analyze this input: "{text}"
        
        Your task is to update the User Profile.
        
        Existing Profile Keys: {existing_keys}
        
        Rules:
        1. If the input contradicts an existing fact, output the SAME KEY with the NEW VALUE (this acts as a correction).
        2. If it's a new fact, create a concise new key.
        3. Ignore temporary states.
        
        Return JSON {{ "Key": "Value" }}.
        """
        
        res = await self.brain.chat([{"role": "system", "content": prompt}], json_mode=True)
        try:
            new_facts = json.loads(res)
            # Filter valid facts
            valid_facts = {k: v for k, v in new_facts.items() if k and v}
            
            if valid_facts:
                # Python's update() method automatically overwrites if keys match
                self.profile.update(valid_facts)
                logger.info(f"?? Profile Update: {valid_facts}")
                await self._save_async()
        except: pass