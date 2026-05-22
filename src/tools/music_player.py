import os
import json
import logging
import pygame
import yt_dlp
import asyncio
import difflib
import random
import time
import re
import subprocess
import urllib.parse

logger = logging.getLogger("Amina.Music")

class MusicPlayer:
    def __init__(self):
        self.library_path = os.environ.get("AMINA_MUSIC_DIR", str(os.path.join(os.path.expanduser("~"), "Music")))
        
        # 1. SETUP HEADLESS DISPLAY (Required for Event System)
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        
        # ... existing variable setup ...
        self.loop_task = None 
        
        self.autoplay_mode = None 
        self.autoplay_query = ""
        self.play_history = []
        self.radio_queue = []

        self.is_downloading = False
        self.last_track = ""
        
        self.is_paused = False
        self.pause_start_time = 0
        self.play_start_time = 0        # For Duration Fallback
        self.current_track_duration = 0 # For Duration Fallback
        
        self.last_pos_check = -1        # For Stuck Tape Logic
        self.silence_strikes = 0        # For Stuck Tape Logic
        self.max_duration = 300000      # 5 Min

        # Phase 3.2: per-user ownership + queue isolation
        self.owner: str | None = None       # which user owns current playback
        self.owner_last_active: float = 0   # time.time() when owner last issued a command
        self._pending: dict = {}             # {user: [(args_dict, raw_input)]} queued requests
        self._deps_cache: dict = {}          # {brain, web, router, source} for pending drain

        current_script = os.path.abspath(__file__)
        self.root_dir = os.path.dirname(os.path.dirname(os.path.dirname(current_script)))
        self.ffmpeg_path = os.path.join(self.root_dir, "ffmpeg.exe")
        self.index_path = os.path.join(self.library_path, "library_index.json")
        self.base_volume = 0.5
        self.is_ducked = False # State flag to handle parallel tasks
        
        if not os.path.exists(self.library_path): os.makedirs(self.library_path)
        if os.path.exists(self.ffmpeg_path):
            logger.info(f"🎵 Music System Online. (FFmpeg found at: {self.ffmpeg_path})")
        else:
            logger.warning(f"⚠️ FFmpeg not found at {self.ffmpeg_path}.")
        
        self.library_index = self._load_index()
        self._scan_files() 
        try:
            # 2. INIT EVENT SYSTEM
            pygame.display.init() 
            pygame.mixer.init()
            pygame.mixer.music.set_volume(self.base_volume)
            
            # 3. DEFINE THE "SONG ENDED" SIGNAL
            self.MUSIC_END = pygame.USEREVENT + 1
            pygame.mixer.music.set_endevent(self.MUSIC_END)
            
        except Exception as e:
            logger.error(f"❌ Audio Init Error: {e}")

    # --- LIBRARIAN ---
    def _load_index(self):
        try:
            with open(self.index_path, 'r', encoding='utf-8') as f: return json.load(f)
        except Exception: return []

    def _save_index(self):
        try:
            with open(self.index_path, 'w', encoding='utf-8') as f: json.dump(self.library_index, f, indent=2)
        except Exception: logger.warning("Failed to save library index")
        
    def _get_duration(self, fpath):
        """Asks FFmpeg for duration. Uses shell=False for path safety."""
        try:
            # Use list format to handle spaces/parens safely
            cmd = [self.ffmpeg_path, "-i", fpath]
            
            # Run without shell=True to prevent cmd injection/parsing errors
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                startupinfo=startupinfo,
                encoding='utf-8',
                errors='ignore'
            )
            
            # Regex to find "Duration: 00:03:45.33"
            m = re.search(r"Duration: (\d{2}):(\d{2}):(\d{2})\.(\d+)", result.stderr)
            if m:
                hours, mins, secs, _ = map(int, m.groups())
                return (hours * 3600) + (mins * 60) + secs
                
        except Exception as e:
            logger.error(f"Duration Probe Failed: {e}")
            
        return 180 # Safe fallback

    # --- CONTROLS ---
    def set_volume(self, v):
        try:
            self.base_volume = max(0.0, min(1.0, v))
            if not self.is_ducked:
                pygame.mixer.music.set_volume(self.base_volume)
        except Exception as e:
            logger.debug(f"set_volume failed (pygame not ready?): {e}")

    def duck(self):
        try:
            self.is_ducked = True
            pygame.mixer.music.set_volume(0.3)
        except Exception as e:
            logger.debug(f"duck failed (pygame not ready?): {e}")

    def unduck(self):
        try:
            self.is_ducked = False
            pygame.mixer.music.set_volume(self.base_volume)
        except Exception as e:
            logger.debug(f"unduck failed (pygame not ready?): {e}")

    def stop(self):
        try:
            self.stop_loop()  # also clears owner + drains pending
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
            self.playback_finish_time = 0
        except Exception as e:
            logger.debug(f"stop failed (pygame not ready?): {e}")
        
    def pause(self): 
        pygame.mixer.music.pause()
        self.is_paused = True
        self.pause_start_time = time.time()
        
    def unpause(self): 
        pygame.mixer.music.unpause()
        if self.is_paused:
            # Shift start time forward by the duration of the pause
            elapsed_pause = time.time() - self.pause_start_time
            self.play_start_time += elapsed_pause
            self.is_paused = False
            
    async def skip(self, router):
        """Forces the next track in the loop."""
        if not self.autoplay_mode:
            self.stop()
            await self.speak(router, "Skipping (Queue empty, stopping).")
        else:
            # 1. Stop Audio
            pygame.mixer.music.stop()
            # 2. Force Timer to expire NOW
            self.playback_finish_time -= 500 
            await self.speak(router, "Skipping...")
            # The background loop will see time=0 and trigger the next song instantly.

    # --- ROUTER WRAPPER (Simplified) ---
    async def speak(self, router, text):
        await router.dispatch(text)

    def _scan_files(self):
        """
        The Lazy Librarian.
        Maintains 'library_index.json' as a LIST of entries.
        Recursively indexes MP3 files in the library path and all subfolders.
        """
        try:
            index_path = os.path.join(self.library_path, "library_index.json")

            # Walk all subdirectories to find every MP3
            files_on_disk = []
            for dirpath, _dirnames, filenames in os.walk(self.library_path):
                for f in filenames:
                    if f.lower().endswith('.mp3'):
                        full_path = os.path.join(dirpath, f)
                        rel_path = os.path.relpath(full_path, self.library_path)
                        files_on_disk.append((f, full_path, rel_path))

            # 1. LOAD EXISTING
            current_map = {}
            if os.path.exists(index_path):
                try:
                    with open(index_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        if isinstance(data, list):
                            for e in data:
                                key = e.get('rel_path') or e.get('filename', '')
                                if key: current_map[key] = e
                        elif isinstance(data, dict):
                            current_map = data
                except Exception: pass

            # 2. LAZY CHECK
            if len(files_on_disk) == len(current_map) and len(files_on_disk) > 0:
                self.library_index = list(current_map.values())
                logger.info(f"💤 Lazy Indexer: Skipped scan. (Disk={len(files_on_disk)} == Index={len(current_map)})")
                return

            # 3. FULL SCAN (Only happens if counts mismatch)
            logger.info(f"📚 Indexing Required. (Disk={len(files_on_disk)} != Index={len(current_map)})")

            new_library_list = []
            for fname, full_path, rel_path in files_on_disk:
                existing = current_map.get(rel_path) or current_map.get(fname, {})

                # Cleanup Display Title
                if existing.get('title') and len(existing['title']) > 10:
                    display_title = existing['title']
                else:
                    clean_name = fname.rsplit('.', 1)[0]
                    # Regex: Remove ID prefix if present
                    match = re.match(r'^[a-zA-Z0-9_-]{11}\s+-\s+(.*)', clean_name)
                    if match: clean_name = match.group(1)
                    display_title = clean_name.replace('_', ' ').title()

                entry = {
                    "filename": fname,
                    "rel_path": rel_path,
                    "path": full_path,
                    "title": display_title,
                    "size": os.path.getsize(full_path),
                    "description": existing.get('description', '')
                }
                new_library_list.append(entry)

            with open(index_path, 'w', encoding='utf-8') as f:
                json.dump(new_library_list, f, indent=2)

            self.library_index = new_library_list
            logger.info(f"✅ Library Index Updated. ({len(new_library_list)} songs)")

        except Exception as e:
            logger.error(f"⚠️ Library Scan Failed: {e}")

    def search_library(self, query):
        """
        Unified Local Search. 
        Matches against Title AND Description (Vibe).
        """
        try:
            # Lazy load if needed
            if not self.library_index: self._scan_files()
            
            candidates = []
            q_clean = query.lower().strip()

            # MODE A: SHUFFLE / RANDOM
            if q_clean in ['random', 'shuffle', 'any']:
                import random
                if not self.library_index: return []
                pick = random.choice(self.library_index)
                result = pick.copy()
                result['id'] = f"local:{pick['filename']}"
                result['score'] = 1.0
                return [result]

            # MODE B: SEARCH (Title + Vibe)
            # Remove filler words to focus on keywords
            q_tokens = set(re.sub(r'[^\w\s]', '', q_clean).split()) - {'by', 'the', 'of', 'play', 'song', 'music', 'listen', 'to'}
            
            for entry in self.library_index:
                display_title = entry['title']
                # Get description (default to empty string if missing)
                description = entry.get('description', '').lower()
                
                # Metric 1: Title Sequence (Exact Phrase)
                seq = difflib.SequenceMatcher(None, q_clean, display_title.lower()).ratio()
                
                # Metric 2: Title Tokens (Keywords)
                f_tokens = set(re.sub(r'[^\w\s]', '', display_title.lower()).split())
                tok = len(q_tokens.intersection(f_tokens)) / len(q_tokens) if q_tokens else 0
                
                # Metric 3: Vibe/Description Match (The Scholar's Work)
                vibe_score = 0
                if description and q_tokens:
                    d_tokens = set(re.sub(r'[^\w\s]', '', description).split())
                    common = q_tokens.intersection(d_tokens)
                    
                    if common:
                        # If we match vibe keywords, give a solid score.
                        # Base 0.5 + bonus for every matching word
                        match_percentage = len(common) / len(q_tokens)
                        vibe_score = 0.5 + (0.45 * match_percentage)
                
                # THE DECISION: Take the MAXIMUM of the three.
                score = max(seq, tok, vibe_score)
                
                if display_title in self.play_history:
                    # Find how many songs ago it was played
                    index_from_now = len(self.play_history) - self.play_history.index(display_title)
                    # The more recent, the higher the penalty (up to 0.4 drop)
                    penalty = 0.4 / index_from_now
                    score -= penalty # Deduct from the final score
                    logger.info(f"📉 Recency Penalty for {display_title}: -{penalty:.2f}")
                
                # Threshold: 0.45 avoids random junk matches
                if score > 0.45:
                    result = entry.copy()
                    result['id'] = f"local:{entry['filename']}"
                    result['score'] = score
                    # We store title_score separately in case we want to prefer titles later
                    result['title_score'] = seq 
                    candidates.append(result)

            # Return Top 10 sorted by best match
            return sorted(candidates, key=lambda x: x.get('score', 0), reverse=True)[:10]

        except Exception as e:
            logger.error(f"Local Search Error: {e}")
            return []
            
    def search_youtube(self, query, limit=5):
        if not query or len(query.strip()) < 2: return []

        logger.info(f"🔍 YouTube Native: '{query}'")
        res = []
        opts = {
            'quiet': True, 'no_warnings': True, 'extract_flat': True,
            'nocheckcertificate': True, 'ignoreerrors': True,
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}}
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch10:{query}", download=False)
                if not info: return []

                candidates = []
                for e in info.get('entries', []):
                    if not e: continue
                    
                    # FIX: NUCLEAR OPTION ON LIVESTREAMS
                    if e.get('is_live') or e.get('was_live'): 
                        continue
                        
                    dur = e.get('duration')
                    # FIX: Filter out 24/7 radio stations that might not be flagged as live but are huge
                    if isinstance(dur, (int, float)) and (dur < 60 or dur > 1200): # Cap at 20 mins
                        continue
                    
                    title_lower = e.get('title', '').lower()
                    score = 0.9 
                    
                    if any(x in title_lower for x in ['audio', 'lyrics', 'lyric', 'visualizer']): 
                        score = 1.0 
                    
                    candidates.append({
                        'id': f"yt:{e['id']}", 'title': e.get('title'), 
                        'channel': e.get('uploader'), 'score': score
                    })
                
                candidates.sort(key=lambda x: x['score'], reverse=True)
                res = candidates[:limit]
        except Exception as e:
            logger.error(f"Search fail: {e}")
        return res

    def play(self, tid, mode="voice"):
        logger.info("✅ PLAYER LOADED: V5-NO-COOKIES (Android Mode)")

        self.is_downloading = True 
        try:
            target_path = ""
            duration = 0

            # 1. ACQUIRE FILE & DURATION
            if tid.startswith("local:"):
                fname = tid.split("local:")[1]
                target_path = os.path.join(self.library_path, fname)
                
                # RECOVERY: If file is gone (Scholar rename), Reload Index
                if not os.path.exists(target_path):
                    logger.warning(f"⚠️ File missing: {fname}. Reloading Index...")
                    self.library_index = self._load_index()
                
                if os.path.exists(target_path):
                    duration = self._get_duration(target_path)
            
            elif tid.startswith("yt:"):
                vid_id = tid.split('yt:')[1]
                url = f"https://www.youtube.com/watch?v={vid_id}"
                
                # ID-based filename (Robust)
                expected_filename = f"{vid_id}.mp3"
                final_path = os.path.join(self.library_path, expected_filename)

                # A. CHECK CACHE
                if os.path.exists(final_path) and os.path.getsize(final_path) > 1000:
                    logger.info(f"✅ Found in cache: {final_path}")
                    target_path = final_path
                    duration = self._get_duration(target_path)
                
                # B. DOWNLOAD
                else:
                    opts = {
                        # STRATEGY: "Dumb" Android Mode.
                        # 1. No Cookies (avoids forcing Web Client/Node requirement)
                        # 2. Force Android Client (bypasses most Bot Checks)
                        'extractor_args': {
                            'youtube': {
                                'player_client': ['android', 'ios']
                            }
                        },
                        'format': 'bestaudio/best', 
                        'noplaylist': True,
                        # REMOVED: 'cookiesfrombrowser' (User Request: It causes conflicts)
                        
                        # Humanization (Keep it safe)
                        'sleep_interval': 5,           
                        'max_sleep_interval': 15,
                        
                        'outtmpl': os.path.join(self.library_path, '%(id)s.%(ext)s'),
                        'postprocessors': [{'key': 'FFmpegExtractAudio','preferredcodec': 'mp3','preferredquality': '192'}],
                        'nocheckcertificate': True, 
                        'ffmpeg_location': self.ffmpeg_path,
                        'quiet': True, 'no_warnings': True,
                    }
                    
                    try:
                        logger.info(f"⬇️ Downloading: {url} (Client: Android/No-Auth)...")
                        with yt_dlp.YoutubeDL(opts) as ydl:
                            ydl.download([url])
                        
                        # C. VERIFY & LOCATE
                        # Find the file even if extension changed (e.g. .m4a -> .mp3)
                        found_file = None
                        for f in os.listdir(self.library_path):
                            if f.startswith(vid_id):
                                found_file = os.path.join(self.library_path, f)
                                break
                        
                        if found_file and os.path.getsize(found_file) > 1000:
                            target_path = found_file
                            duration = self._get_duration(target_path)
                        else:
                            logger.error(f"❌ Download failed. File not found for ID: {vid_id}")
                            return

                        self._scan_files()
                    except Exception as e: 
                        logger.error(f"DL Error: {e}")
                        return
            
            if mode == "text":
                # --- REMOTE PLAYBACK (Virtual DJ) ---
                # 1. Stop local audio so it doesn't double-play
                pygame.mixer.music.stop()
                    
                # 2. Encode path for URL
                safe_path = urllib.parse.quote(target_path)
                stream_url = f"/api/stream_music?path={safe_path}"
                    
                # 3. Send Command to Browser
                # We need to access the server's broadcast function. 
                # Ideally, pass 'router' to play(), but for now we can rely on the loop calling it.
                # Since play is sync, we can't await. We rely on the loop to send the text, 
                # OR we make play() return the URL and let the caller handle it.
                    
                # Let's handle state tracking here:
                self.is_remote_playback = True
                self.play_start_time = time.time()
                self.current_track_duration = duration
                self.playback_finish_time = time.time() + duration
                self.is_paused = False
                    
                logger.info(f"📡 Streaming Remote: {target_path}")
                return stream_url # Return URL to caller

            else:
                # --- LOCAL PLAYBACK (Pygame) ---
                self.is_remote_playback = False
                time.sleep(0.5) 
                pygame.mixer.music.load(target_path)
                pygame.mixer.music.play()
                    
                self.play_start_time = time.time()
                self.current_track_duration = duration
                self.last_pos_check = -1
                self.silence_strikes = 0
                self.playback_finish_time = time.time() + duration - 2
                self.is_paused = False
                logger.info(f"▶️ Playing Local: {target_path}")
                return None

        finally:
            self.is_downloading = False

    async def _radio_loop(self, brain, router, web):
        logger.info(f"🔄 Music Loop Started: {self.autoplay_mode}")
        await asyncio.sleep(5) 
        
        self.last_pos_check = -1
        self.silence_strikes = 0

        while self.autoplay_mode:
            try:
                should_trigger_next = False
                
                if not self.is_paused and not self.is_downloading:
                    # 1. DRIVER CHECK (Milliseconds)
                    current_pos = pygame.mixer.music.get_pos()
                    
                    # 2. CLOCK CHECK (Seconds) - The Fallback
                    elapsed_time = time.time() - self.play_start_time
                    
                    # --- DEBUG PRINT ---
                    # print(f"DEBUG: Pos={current_pos}ms | Elapsed={elapsed_time:.1f}s | Limit={self.current_track_duration}s")

                    # Case A: Driver says stopped (-1)
                    if current_pos == -1:
                        logger.info("⏱️ Watchdog: Driver reported stop (-1).")
                        should_trigger_next = True
                    
                    # Case B: Stuck Tape (Driver is lying/frozen)
                    elif current_pos == self.last_pos_check:
                        self.silence_strikes += 1
                        if self.silence_strikes >= 4: # 4 strikes = ~12 seconds stuck
                            logger.warning(f"⚠️ Watchdog: Audio stuck at {current_pos}ms. Forcing next.")
                            should_trigger_next = True
                    
                    # Case C: Duration Fallback (Driver is looping or broken)
                    # We add 10s buffer to allow for fadeouts
                    elif self.current_track_duration > 0 and elapsed_time > (self.current_track_duration + 10):
                        logger.warning(f"⚠️ Watchdog: Time limit exceeded ({elapsed_time:.1f}s > {self.current_track_duration}s).")
                        should_trigger_next = True
                        
                    else:
                        # Everything is fine
                        self.silence_strikes = 0
                        self.last_pos_check = current_pos
                        
                    # Case D: Absolute Safety Cap (5 mins)
                    if elapsed_time > 300: 
                         should_trigger_next = True
                         
                # 3. TRIGGER NEXT TRACK
                if should_trigger_next:
                    self.last_pos_check = -1
                    self.silence_strikes = 0
                    
                    next_track_id = None
                    next_track_title = ""
                    
                    # --- A. REFILL QUEUE (Spotify Logic) ---
                    if self.autoplay_mode == "radio" and not self.radio_queue:
                        logger.info(f"Empty Queue. Refilling for vibe: '{self.autoplay_query}'...")
                        
                            # --- THE TRANSLATOR ---
                        prompt = [{
                            "role": "system", 
                            "content": f"""
                            USER REQUEST: '{self.autoplay_query}'
                                
                            1. ANALYZE UNCERTAINTY: If the request is broad (e.g. 'Pop'), you are the Curator.
                               Pick a THEME (e.g. 'Synthesizer-heavy 80s' or '2000s Catchy Lyrics').
                            2. GENERATE POOL: Identify 20 songs fitting that theme.
                            3. CURATE: Pick the best 5 for a cohesive progression.
                            4. SPECIFICITY RULE: If the user was specific (e.g. 'Armin van Buuren'), 
                               stay STRICTLY within that artist/genre.
                                
                            OUTPUT FORMAT:
                            THEME: [Your chosen creative reason]
                            [Title - Artist] x 5
                            """
                            }]
                        
                        raw = await brain.chat_text(prompt)
                        lines = raw.strip().split('\n')
                        
                        # 1. Extract Theme
                        theme_note = next((l for l in lines if "THEME:" in l), "Just a mix for you.")
                        clean_theme = theme_note.replace('THEME:', '').strip()
                        
                        # 2. Extract Songs (Strict Filtering)
                        batch = []
                        for line in lines:
                            clean = re.sub(r'^[\d\-\.\s]+', '', line).strip()
                            clean = clean.replace('"', '').replace("'", "")
                            # FIX: Explicitly ignore the THEME line so it's not queued as a song
                            if len(clean) > 3 and "Title - Artist" not in clean and "THEME:" not in clean:
                                batch.append(clean)

                        if batch:
                            # Announce the Vibe Change (Async handled below)
                            # We queue the theme intro immediately
                            await self.speak(router, f"I've curated a new set: {clean_theme}", "voice")
                            
                            # Filter repeats
                            batch = [s for s in batch if s not in self.play_history]
                            self.radio_queue.extend(batch)
                            logger.info(f"✅ Queue Refilled with {len(batch)} tracks.")
                        else:
                            # Fallback
                            res = await web.search(f"songs like {self.last_track or self.autoplay_query}")
                            self.radio_queue.append(self.autoplay_query)

                    # --- B. SELECT TRACK ---
                    # 1. Shuffle Mode
                    if self.autoplay_mode == "shuffle" and self.library_index:
                        pool = [e for e in self.library_index if e['title'] not in self.play_history]
                        if not pool: pool = self.library_index
                        if pool:
                            pick = random.choice(pool)
                            next_track_id = f"local:{pick['filename']}"
                            next_track_title = pick['title']

                    # 2. Radio Mode
                    elif self.autoplay_mode == "radio" and self.radio_queue:
                        next_query = self.radio_queue.pop(0)
                        logger.info(f"Radio picking: {next_query}")

                        # Try Local
                        loc = self.search_library(next_query)
                        if loc and loc[0]['score'] > 0.8:
                            next_track_id = loc[0]['id']
                            next_track_title = loc[0]['title']
                        else:
                            # Try YouTube
                            yt = await asyncio.to_thread(self.search_youtube, next_query, 1)
                            if yt:
                                next_track_id = yt[0]['id']
                                next_track_title = yt[0]['title']

                    # 3. Playlist Mode (direct file paths from playlist_manager)
                    elif self.autoplay_mode == "playlist" and self.radio_queue:
                        next_entry = self.radio_queue.pop(0)
                        if next_entry.startswith("playlist:"):
                            rel_path = next_entry.split("playlist:", 1)[1]
                            playlists_dir = os.path.join(self.library_path, "Amina Generations")
                            full_path = os.path.join(playlists_dir, rel_path)
                            if os.path.exists(full_path):
                                # Play directly via pygame (no download needed)
                                try:
                                    pygame.mixer.music.stop()
                                    pygame.mixer.music.load(full_path)
                                    pygame.mixer.music.play()
                                    self.play_start_time = time.time()
                                    self.current_track_duration = self._get_duration(full_path)
                                    self.playback_finish_time = time.time() + self.current_track_duration - 2
                                    self.is_paused = False
                                    next_track_title = os.path.splitext(os.path.basename(full_path))[0]
                                    logger.info(f"Playlist: playing {next_track_title}")
                                    await self.speak(router, f"Up next: {next_track_title}")
                                except Exception as e:
                                    logger.error(f"Playlist playback error: {e}")
                                # Skip the normal execution path below
                                next_track_id = None
                            else:
                                logger.warning(f"Playlist file missing: {full_path}")
                    elif self.autoplay_mode == "playlist" and not self.radio_queue:
                        # Playlist exhausted
                        await self.speak(router, "Playlist finished.")
                        self.autoplay_mode = None

                    # --- C. EXECUTION (ASYNC) ---
                    if next_track_id:
                        self.is_downloading = True                       
                        
                        dj_speech = f"Up next: {next_track_title}"
                        
                        await asyncio.gather(
                            self.speak(router, dj_speech, "voice"),
                            asyncio.to_thread(self.play, next_track_id)
                        )
                    else:
                        logger.warning("Auto-DJ failed to find track. Retrying...")
                        await asyncio.sleep(2)

            except Exception as e:
                logger.error(f"Loop Error: {e}")
                self.is_downloading = False 
            
            await asyncio.sleep(3)
   
    def start_loop(self, mode, query, brain, router, web):
        """Kicks off the background task."""
        self.stop_loop() 
        self.autoplay_mode = mode
        self.autoplay_query = query
        self.radio_queue = [] # Reset queue on new start
        
        # Pass 'web' to the loop
        self.loop_task = asyncio.create_task(self._radio_loop(brain, router, web))

    def stop_loop(self):
        """Kills the background task and releases ownership."""
        self.autoplay_mode = None
        if self.loop_task:
            self.loop_task.cancel()
            self.loop_task = None
        prev_owner = self.owner
        self.owner = None
        if prev_owner and self._pending:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._drain_pending())
            except RuntimeError:
                pass  # No running loop (test context)

    async def _drain_pending(self):
        """Play the next queued request after ownership releases."""
        for user in list(self._pending.keys()):
            queue = self._pending.get(user, [])
            if queue:
                args, raw_input = queue.pop(0)
                if not queue:
                    del self._pending[user]
                deps = self._deps_cache
                if deps:
                    logger.info(f"[Music] Draining pending request for {user}")
                    await self.process_request(
                        args=args, brain=deps.get("brain"), web=deps.get("web"),
                        router=deps.get("router"), source=deps.get("source", "text"),
                        raw_input=raw_input, requesting_user=user,
                    )
                break  # One user's request at a time

    async def enrich_entry(self, track_id, brain):
        if not track_id.startswith("local:"): return
        filename = track_id.split("local:")[1]
        entry = next((e for e in self.library_index if e['filename'] == filename), None)
        if not entry or (entry.get('description') and len(entry['description']) > 10): return

        try:
            prompt = [
                {"role": "system", "content": "You are a music database tagger. Output RAW DATA ONLY."}, 
                {"role": "user", "content": f"""
                Analyze '{entry['title']}'. 
                Return a comma-separated list of keywords filling these 4 categories:
                1. GENRE (e.g. House, Pop, Rock)
                2. MOOD (e.g. Sad, Hype, Chill, Dark)
                3. ERA (e.g. 2010s, 2020s, 90s)
                4. ENERGY (Low, Mid, High)

                EXAMPLE OUTPUT: Electro House, Energetic, 2010s, High Energy
                """}
            ]
            raw_response = await brain.chat_text(prompt)
            
            # SANITIZATION LAYER (The Muzzle)
            # 1. Flatten newlines to commas
            clean = raw_response.replace("\n", ", ")
            # 2. Strip common labels if she ignores instructions
            clean = re.sub(r'(Genre|Mood|Era|Instruments|Analysis|Keywords|:)', '', clean, flags=re.IGNORECASE)
            # 3. Split, strip whitespace, and filter out long conversational sentences
            tokens = [t.strip() for t in clean.split(',') if 2 < len(t.strip()) < 30]
            
            final_desc = ", ".join(tokens)

            entry['description'] = final_desc
            self._save_index()
            logger.info(f"📝 Enriched Metadata for '{entry['title']}': {final_desc}")
        except Exception as e:
            logger.warning(f"Metadata enrichment failed: {e}")

    # --- PROCESSOR ---
    async def process_request(self, args, brain, web, router, source, raw_input="", requesting_user=None):
        # Cache deps so pending drain can replay queued requests
        self._deps_cache = {"brain": brain, "web": web, "router": router, "source": source}

        act = args.get('action', 'play')

        # Phase 3.2: ownership check for playback-initiating actions
        _PLAYBACK_ACTIONS = {"play", "radio", "shuffle", "playlist"}
        if requesting_user and act in _PLAYBACK_ACTIONS:
            if self.owner and self.owner != requesting_user:
                idle_time = time.time() - self.owner_last_active
                if idle_time < 60:
                    # Owner is active — queue this request
                    self._pending.setdefault(requesting_user, []).append((args, raw_input))
                    await self.speak(router, f"Music is currently playing for {self.owner}. Your request is queued.")
                    logger.info(f"[Music] Queued {act} for {requesting_user} (owner: {self.owner})")
                    return
                # Owner idle >60s — take over silently
                logger.info(f"[Music] {requesting_user} taking over from idle owner {self.owner}")
            self.owner = requesting_user
            self.owner_last_active = time.time()
        elif requesting_user and self.owner == requesting_user:
            self.owner_last_active = time.time()
        
        # 1. SELECT TARGET (Voice vs. JSON)
        # We prefer raw_input to catch "Title by Artist" patterns the LLM might truncate
        if raw_input and len(raw_input) > len(args.get('song', '') or ''):
            target = raw_input
        else:
            target = args.get('song') or args.get('description') or ""
        
        # 2. CLEANUP: The "Car Wash" for your input
        clean_target = target.lower()
        
        # A. Remove conversational/technical filler
        garbage = [
            "play", "queue", "shuffle", "radio", "music", "song", "track", 
            "for me", "please", "can you", "could you", "would you", 
            "amina", "hey", "download", "tool", "app", "player", 
            "using", "with", " in ", " on ", " er ", " um "
        ]
        for g in garbage: 
            clean_target = clean_target.replace(g, " ") # Replace with space to prevent word fusion
            
        # B. Regex: Remove symbols (keeps letters, numbers, hyphens, apostrophes)
        # This fixes the leading ",  " and trailing "?" seen in your logs
        clean_target = re.sub(r'[^\w\s\-\']', '', clean_target)
        
        
        if act == "stop":
            self.stop()
            await self.speak(router, "Stopped.")
            return
        elif act == "pause":
            self.pause()
            await self.speak(router, "Paused.")
            return
        elif act == "unpause":
            self.unpause()
            await self.speak(router, "Unpaused.")
            return
        elif act == "skip" or act == "next":
            await self.skip(router)
            return
        elif act in ["volume_down", "volume_up"]:
            self.set_volume(self.base_volume + (0.2 if act == "volume_up" else -0.2))
            await self.speak(router, "Volume adjusted.")
            return
        elif act == "shuffle":
            self.playback_finish_time = time.time() - 1
            if len(clean_target) > 2:
                # Seeded Shuffle (e.g. "Shuffle some Jazz")
                await self.speak(router, f"Queuing {clean_target} shuffle.")
                # Start loop with 'shuffle' mode and the description as context
                self.start_loop("shuffle", clean_target, brain, router, web)
            else:
                # Blind Shuffle
                await self.speak(router, "Shuffling library.")
                self.start_loop("shuffle", "", brain, router, web)
                # Kickstart immediately
                await self.skip(router)
            return
        elif act == "radio":
            vibe = clean_target or "trending"
            await self.speak(router, f"Tuning into {vibe} radio.")
            self.playback_finish_time = time.time() - 1
            self.start_loop("radio", vibe, brain, router, web)
            return
        
        elif act == "play":           
            # 1. CLEAN QUERY
            if not clean_target:
                if self.is_paused: self.unpause()
                else: await self.speak(router, "What should I play?")
                return

            target_query = clean_target 
            force_discovery = False
            self.stop_loop()

            async def dj_lane():
                prompt = [{"role": "system", "content": "Give a 1-sentence intro. NO JSON."}, {"role": "user", "content": f"Play: {target_query}"}]
                intro = await brain.chat_text(prompt)
                if "{" not in intro: await self.speak(router, intro)
                
            async def music_lane():
                cands = []
                if not force_discovery:
                    # A. FAST SEARCH
                    cands = self.search_library(target_query)
                    
                    # FIX 2: Raise Standard to 0.8 (B-). 
                    # If local match is weak (e.g. 0.65), force Translator/YouTube check.
                    if (not cands) or (cands and cands[0]['score'] < 0.8):
                        
                        # B. TRANSLATOR (Only if query is complex)
                        if len(target_query) > 3:
                            prompt = [{"role": "system", "content": "Convert to 4 comma-separated tags (Genre, Mood, Era). NO SENTENCES."}, {"role": "user", "content": target_query}]
                            try:
                                tags = await brain.chat_text(prompt)
                                vibe_cands = self.search_library(tags)
                                if vibe_cands:
                                    # If Vibe match is better than the weak text match, use it
                                    if not cands or vibe_cands[0]['score'] > cands[0]['score']:
                                        cands = vibe_cands
                            except Exception: pass

                    # C. YOUTUBE FALLBACK
                    # If best candidate is STILL weak (< 0.85), check YouTube
                    if not cands or cands[0]['score'] < 0.85:
                        yt = await asyncio.to_thread(self.search_youtube, target_query, 4)
                        cands = sorted(cands + yt, key=lambda x: x.get('score', 0), reverse=True)

                if (not cands) and force_discovery:
                    prompt = [
                        {"role": "system", "content": "Recommend a song for this vibe. Output Title - Artist ONLY."}, 
                        {"role": "user", "content": f"Vibe: {target_query}"}
                    ]
                    rec = await brain.chat_text(prompt)
                    clean_rec = rec.replace('"','').strip()
                    cands = await asyncio.to_thread(self.search_youtube, clean_rec, 1)

                if cands:
                    target_id = cands[0]['id']
                    
                    # Check Router Mode
                    # (You need to pass 'router.active_mode' into play or check it here)
                    current_mode = router.active_mode 
                    
                    # Run Play
                    url = await asyncio.to_thread(self.play, target_id, current_mode)
                    
                    if url:
                        from src.interface.server import broadcast_event
                        await broadcast_event({"type": "play_url", "url": url})

                    if target_id.startswith("yt:"): self._scan_files()

            await asyncio.gather(dj_lane(), music_lane())