import json
import os
import asyncio
import logging
import datetime
from dateutil import parser
from dateutil.relativedelta import relativedelta
from typing import List, Dict, Optional

# Configure logging
logger = logging.getLogger("Amina.Scheduler")

class AsyncScheduler:
    def __init__(self):
        self.data_dir = os.path.join(os.path.dirname(__file__), '../../data')
        self.schedule_file = os.path.join(self.data_dir, "schedule.json")
        
        # Ensure directory exists immediately (sync is fine here at startup)
        os.makedirs(self.data_dir, exist_ok=True)
        
        # Cache the schedule in memory to reduce reads
        self.cache: List[Dict] = []
        self.done_log: List[Dict] = []
        self._load_cache_sync()

    def _load_cache_sync(self):
        """Initial synchronous load for startup."""
        if not os.path.exists(self.schedule_file):
            self.cache = []
            return
        try:
            with open(self.schedule_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.cache = data.get("calendar", [])
                self.done_log = data.get("done", [])
        except Exception as e:
            logger.error(f"Failed to load schedule: {e}")
            self.cache = []
            self.done_log = []

    async def _save_schedule_async(self):
        """Offloads the save operation to a thread to prevent blocking the event loop."""
        loop = asyncio.get_running_loop()
        data = {"calendar": self.cache, "done": self.done_log}

        def write_file():
            with open(self.schedule_file, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)

        await loop.run_in_executor(None, write_file)

    async def add_task(self, 
                       subject: str, 
                       time_str: str, 
                       task_type: str = "reminder", 
                       payload: Optional[dict] = None, 
                       repeat: str = "once") -> str:
        """
        Adds a task to the schedule.
        
        Args:
            subject: Human readable description.
            time_str: ISO format or natural language (e.g. "in 5 minutes").
            task_type: "reminder" (speak) or "command" (execute tool).
            payload: Optional args for the command (e.g. {"device": "lights", "state": "off"}).
            repeat: "once", "daily", "weekly", "monthly", or "hourly".
        """
        try:
            # Parse time (Naive objects are assumed to be Local -> converted to UTC)
            dt = parser.parse(time_str)
            if dt.tzinfo is None:
                dt = dt.astimezone() # Assume local system time
            
            iso_time = dt.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
            
        except Exception as e:
            logger.error(f"Time parsing error: {e}")
            return f"I could not understand the time '{time_str}'."

        event = {
            "id": datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S%f"),
            "subject": subject,
            "time": iso_time,
            "type": task_type,     # distinguish speech vs action
            "payload": payload or {},
            "repeat": repeat,
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        }

        self.cache.append(event)
        await self._save_schedule_async()
        
        logger.info(f"Scheduled: {subject} at {iso_time}")
        return f"Task scheduled: '{subject}' for {iso_time}."

    async def poll(self) -> List[Dict]:
        """
        Checks for due tasks. 
        Returns a list of task objects to be executed by the Main Service.
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        due_tasks = []
        remaining_tasks = []
        dirty = False

        for event in self.cache:
            try:
                event_time = parser.parse(event["time"])
                
                # Check if time has passed
                if event_time <= now:
                    due_tasks.append(event)
                    dirty = True
                    
                    # Handle Recurrence
                    if event.get("repeat") == "daily":
                        next_time = event_time + datetime.timedelta(days=1)
                        event["time"] = next_time.isoformat().replace("+00:00", "Z")
                        remaining_tasks.append(event)
                    elif event.get("repeat") == "weekly":
                        next_time = event_time + datetime.timedelta(weeks=1)
                        event["time"] = next_time.isoformat().replace("+00:00", "Z")
                        remaining_tasks.append(event)
                    elif event.get("repeat") == "monthly":
                        next_time = event_time + relativedelta(months=1)
                        event["time"] = next_time.isoformat().replace("+00:00", "Z")
                        remaining_tasks.append(event)
                    elif event.get("repeat") == "hourly":
                        next_time = event_time + datetime.timedelta(hours=1)
                        event["time"] = next_time.isoformat().replace("+00:00", "Z")
                        remaining_tasks.append(event)
                    # "once" events are simply dropped from remaining_tasks
                else:
                    remaining_tasks.append(event)
            except Exception as e:
                logger.error(f"Corrupt event found and removed: {e}")
                dirty = True

        if dirty:
            self.cache = remaining_tasks
            await self._save_schedule_async()

        return due_tasks

    async def cancel_task(self, subject_or_id: str = None, cancel_all: bool = False) -> str:
        """Cancel scheduled tasks by subject keyword or ID.

        Args:
            subject_or_id: Partial match on subject or exact ID. If None and cancel_all=True, clears everything.
            cancel_all: If True, cancel all tasks.

        Returns:
            Human-readable result string.
        """
        if cancel_all:
            count = len(self.cache)
            self.cache = []
            await self._save_schedule_async()
            return f"Cancelled all {count} scheduled tasks." if count else "No tasks to cancel."

        if not subject_or_id:
            return "Please specify what to cancel."

        needle = subject_or_id.lower()
        original_count = len(self.cache)
        self.cache = [e for e in self.cache
                      if e.get("id") != subject_or_id and needle not in e.get("subject", "").lower()]
        removed = original_count - len(self.cache)

        if removed:
            await self._save_schedule_async()
            return f"Cancelled {removed} task(s) matching '{subject_or_id}'."
        return f"No tasks found matching '{subject_or_id}'."

    async def snooze_task(self, keyword: str, delta: datetime.timedelta) -> str:
        """Push all tasks matching keyword forward by delta.

        Args:
            keyword: Partial match on subject (case-insensitive).
            delta: How far to push the fire time into the future.

        Returns:
            Human-readable result string.
        """
        needle = keyword.lower()
        matches = [e for e in self.cache if needle in e.get("subject", "").lower()]
        if not matches:
            return f"No tasks found matching '{keyword}'."

        hours, remainder = divmod(int(delta.total_seconds()), 3600)
        minutes = remainder // 60
        if hours and minutes:
            delta_display = f"{hours}h {minutes}m"
        elif hours:
            delta_display = f"{hours}h"
        else:
            delta_display = f"{minutes}m"

        for task in matches:
            old_time = parser.parse(task["time"])
            new_time = old_time + delta
            task["time"] = new_time.isoformat().replace("+00:00", "Z")

        await self._save_schedule_async()

        if len(matches) == 1:
            new_display = matches[0]["time"][:16].replace("T", " ")
            return f"Snoozed '{matches[0]['subject']}' by {delta_display} → {new_display} UTC."
        return f"Snoozed {len(matches)} task(s) matching '{keyword}' by {delta_display}."

    async def reschedule_task(self, keyword: str, new_time: "datetime.datetime") -> str:
        """Set all tasks matching keyword to a new absolute fire time.

        Args:
            keyword: Partial match on subject (case-insensitive).
            new_time: New UTC-aware datetime to fire at.

        Returns:
            Human-readable result string.
        """
        needle = keyword.lower()
        matches = [e for e in self.cache if needle in e.get("subject", "").lower()]
        if not matches:
            return f"No tasks found matching '{keyword}'."

        new_iso = new_time.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        for task in matches:
            task["time"] = new_iso

        await self._save_schedule_async()

        new_display = new_iso[:16].replace("T", " ")
        if len(matches) == 1:
            return f"Rescheduled '{matches[0]['subject']}' → {new_display} UTC."
        return f"Rescheduled {len(matches)} task(s) matching '{keyword}' → {new_display} UTC."

    async def mark_done(self, keyword: str) -> str:
        """Mark matching tasks as completed — removes from active queue and records in done log.

        Args:
            keyword: Case-insensitive substring to match against task subjects.

        Returns:
            Human-readable result string.
        """
        needle = keyword.lower()
        matches = [e for e in self.cache if needle in e.get("subject", "").lower()]
        if not matches:
            return f"No tasks found matching '{keyword}'."

        completed_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        for task in matches:
            self.done_log.append({**task, "completed_at": completed_at})

        self.cache = [e for e in self.cache if needle not in e.get("subject", "").lower()]
        await self._save_schedule_async()

        if len(matches) == 1:
            return f"Marked '{matches[0]['subject']}' as done."
        return f"Marked {len(matches)} task(s) matching '{keyword}' as done."

    def get_upcoming_summary(self, limit=3) -> str:
        """Sync method for the LLM to 'see' the calendar context."""
        if not self.cache:
            return "No upcoming events."

        # Sort by time
        sorted_events = sorted(self.cache, key=lambda x: x["time"])
        upcoming = sorted_events[:limit]

        return "\n".join([f"- [{e['type'].upper()}] {e['time']}: {e['subject']}" for e in upcoming])