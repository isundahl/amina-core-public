import os
import json
import shutil
import logging
import random
import re
import asyncio
import subprocess
import time

import requests

logger = logging.getLogger("Amina.Playlist")

# Max chars for a playlist folder name (leaves room for path prefix)
_MAX_PLAYLIST_NAME_LEN = 80

def _sanitize_playlist_name(name: str, fallback: str = "New Playlist") -> str:
    """Sanitize a playlist name for use as a Windows folder name.

    Strips Windows-illegal chars, limits length, and falls back to a default
    if the result is empty or clearly LLM narration (too long, multi-sentence).
    """
    # Strip Windows-illegal chars
    safe = re.sub(r'[<>:"/\\|?*\r\n]', '', name).strip()
    # Collapse multiple spaces
    safe = re.sub(r'\s+', ' ', safe)
    # Strip leading/trailing dots (Windows filesystem quirk)
    safe = safe.strip('. ')
    # If the name looks like LLM narration (multiple sentences or very long), reject it
    if len(safe) > _MAX_PLAYLIST_NAME_LEN:
        # Try to extract a short title-like portion (before first sentence end)
        title_match = re.search(r'^([^.!?]{3,60})', safe)
        if title_match:
            safe = title_match.group(1).strip()
        else:
            safe = safe[:_MAX_PLAYLIST_NAME_LEN].rsplit(' ', 1)[0].strip()
    return safe or fallback


def _get_intro_creativity_guidance(intro_creativity):
    """Return LLM prompt guidance for DJ intro style based on creativity level."""
    if intro_creativity <= 1:
        return (
            "The DJ intro is a short spoken line (6-12 words). Keep it SIMPLE and straightforward. "
            "Use standard radio-style transitions that mention the song and artist. Examples:\n"
            '- "Next up, Midnight Circuit by Neon Drift."\n'
            '- "Here\'s Sunlit Frequencies from Glass Cathedral."\n'
            '- "Coming up, Chrome Horizon by Neon Drift."\n'
            '- "Now playing Electric Dreams by Pulse Array."'
        )
    elif intro_creativity >= 3:
        return (
            "The DJ intro is a short spoken line (6-14 words) with BIG personality and creative flair. "
            "Be poetic, funny, dramatic, or surprising. Set the vibe with metaphors, humor, or hype. "
            "Do NOT use generic phrases like 'up next' or 'here comes'. Examples:\n"
            '- "This one\'s a little electronic dance with data dreams."\n'
            '- "Buckle up, we\'re going full synthwave with Neon Drift."\n'
            '- "Warning: this track may cause involuntary dancing."\n'
            '- "Close your eyes. The frequencies will find you."'
        )
    else:
        return (
            "The DJ intro is a short spoken line (6-14 words) with personality and flair. "
            "It can mention the song name or artist, or just set the vibe. "
            "Be creative but not over-the-top. Avoid generic phrases like 'up next'. Examples:\n"
            '- "This one\'s a little electronic dance with data dreams."\n'
            '- "Buckle up, we\'re going full synthwave with Neon Drift."\n'
            '- "Time to slow it down and feel the frequencies."\n'
            '- "You asked for heat? Chrome Horizon delivers."'
        )


async def generate_intro_for_track(brain, track_title, track_artist, intro_creativity=2, playlist_context=""):
    """Generate a DJ intro for a single track using the LLM.

    Used for regenerating individual intros and generating intros for library tracks.
    """
    guidance = _get_intro_creativity_guidance(intro_creativity)
    prompt = [{"role": "system", "content": f"""You are a radio DJ writing a short intro for a song.

Song: "{track_title}" by {track_artist}
{f"Playlist context: {playlist_context}" if playlist_context else ""}

{guidance}

Output ONLY the intro line, nothing else. No quotes around it."""}]

    try:
        raw = await brain.chat_text(prompt, inject_persona=False)
        intro = raw.strip().strip('"\'')
        # Take only first line if LLM rambles
        if '\n' in intro:
            intro = intro.split('\n')[0].strip()
        return intro
    except Exception as e:
        logger.warning(f"Intro generation failed for '{track_title}': {e}")
        return f"Next up, {track_title} by {track_artist}."


class PlaylistManager:
    """Manages playlist creation, listing, and playback from the local music library."""

    _background_tasks = set()  # prevent GC of fire-and-forget tasks

    def __init__(self, music_player):
        self.music_player = music_player
        self.library_path = music_player.library_path
        self.playlists_dir = os.path.join(self.library_path, "Amina Generations")
        if not os.path.exists(self.playlists_dir):
            os.makedirs(self.playlists_dir)

    def list_playlists(self):
        """Returns list of playlist names (subdirectories in Amina Generations)."""
        playlists = []
        for entry in os.listdir(self.playlists_dir):
            full = os.path.join(self.playlists_dir, entry)
            if os.path.isdir(full):
                songs = [f for f in os.listdir(full) if f.endswith('.mp3')]
                playlists.append({"name": entry, "song_count": len(songs)})
        return playlists

    def get_playlist_songs(self, name):
        """Returns list of song filenames in a playlist."""
        playlist_dir = os.path.join(self.playlists_dir, name)
        if not os.path.isdir(playlist_dir):
            return None
        return [f for f in os.listdir(playlist_dir) if f.endswith('.mp3')]

    def create_playlist(self, name, song_paths):
        """Creates a playlist folder and copies songs into it.

        Args:
            name: Playlist folder name
            song_paths: List of rel_path or filename strings from the library index

        Returns:
            dict with name, path, song_count, and copied list
        """
        # Sanitize folder name
        safe_name = _sanitize_playlist_name(name, "New Playlist")

        playlist_dir = os.path.join(self.playlists_dir, safe_name)
        os.makedirs(playlist_dir, exist_ok=True)

        copied = []
        for path_str in song_paths:
            src = os.path.join(self.library_path, path_str)
            # Flatten into playlist dir using just the filename
            fname = os.path.basename(path_str)
            dst = os.path.join(playlist_dir, fname)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                    copied.append(fname)
                except Exception as e:
                    logger.warning(f"Failed to copy {path_str}: {e}")
            elif os.path.exists(dst):
                copied.append(fname)  # Already there

        logger.info(f"Created playlist '{safe_name}' with {len(copied)} songs")
        return {
            "name": safe_name,
            "path": playlist_dir,
            "song_count": len(copied),
            "copied": copied
        }

    def delete_playlist(self, name):
        """Removes a playlist folder and its contents."""
        playlist_dir = os.path.join(self.playlists_dir, name)
        if not os.path.isdir(playlist_dir):
            return False
        shutil.rmtree(playlist_dir)
        logger.info(f"Deleted playlist '{name}'")
        return True

    def _pre_filter(self, request, index, max_results=500):
        """Pre-filter the library index by keyword matching to reduce token count.

        Scores each song by how many request keywords appear in its title or description.
        Returns the top max_results entries sorted by relevance.
        """
        keywords = set(re.findall(r'[a-z]+', request.lower()))
        # Remove common stop words
        keywords -= {'a', 'an', 'the', 'and', 'or', 'of', 'to', 'for', 'in', 'my',
                      'me', 'i', 'some', 'with', 'like', 'from', 'that', 'this',
                      'make', 'create', 'build', 'playlist', 'songs', 'music', 'want'}
        keywords.discard('')

        if not keywords:
            # No useful keywords — return everything (truncated)
            return index[:max_results]

        scored = []
        for entry in index:
            text = (entry.get('title', '') + ' ' + entry.get('description', '')).lower()
            score = sum(1 for kw in keywords if kw in text)
            if score > 0:
                scored.append((score, entry))

        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)
        filtered = [entry for _, entry in scored[:max_results]]

        if len(filtered) < 20:
            # Not enough keyword matches — pad with random entries
            used = {id(e) for e in filtered}
            for entry in index:
                if id(entry) not in used:
                    filtered.append(entry)
                if len(filtered) >= max_results:
                    break

        logger.info(f"Pre-filter: {len(index)} songs -> {len(filtered)} candidates for '{request}'")
        return filtered

    async def build_playlist_with_brain(self, request, brain):
        """Uses the brain to select songs from the library matching a user request.

        Args:
            request: User's description (genre, mood, artist, song names, etc.)
            brain: The LLM client for smart selection

        Returns:
            List of rel_path strings selected from the library
        """
        index = self.music_player.library_index
        if not index:
            self.music_player._scan_files()
            index = self.music_player.library_index

        # Pre-filter to avoid exceeding context window
        candidates = self._pre_filter(request, index)

        # Build a compact catalog for the brain
        catalog_lines = []
        for i, entry in enumerate(candidates):
            desc = entry.get('description', '')
            line = f"{i}. {entry['title']}"
            if desc:
                line += f" [{desc}]"
            catalog_lines.append(line)

        catalog_str = "\n".join(catalog_lines)

        prompt = [{
            "role": "system",
            "content": f"""You are a music curator. The user wants a playlist.

USER REQUEST: {request}

MUSIC LIBRARY (index number. title [tags]):
{catalog_str}

INSTRUCTIONS:
- Pick 10-20 songs from the library that best match the request.
- If the request mentions specific songs or artists, pick those first.
- If the request is a genre/mood/style, pick songs that fit.
- Output ONLY the index numbers, comma-separated. Nothing else.
- Example output: 3,7,12,45,67,2,89
- If fewer than 5 songs match, pick the closest ones you can find."""
        }]

        try:
            raw = await brain.chat_text(prompt, inject_persona=False)
            # Parse comma-separated numbers
            numbers = re.findall(r'\d+', raw)
            selected = []
            for n in numbers:
                idx = int(n)
                if 0 <= idx < len(candidates):
                    # Use rel_path if available, fall back to filename
                    entry = candidates[idx]
                    selected.append(entry.get('rel_path', entry['filename']))
            return selected
        except Exception as e:
            logger.error(f"Brain playlist selection failed: {e}")
            return []

    def _concatenate_tracks(self, track_paths, output_path):
        """Concatenate multiple MP3 files into one using ffmpeg concat demuxer.

        Args:
            track_paths: List of absolute paths to MP3 files (in order)
            output_path: Absolute path for the output MP3

        Returns:
            True on success, False on failure
        """
        if not track_paths:
            return False

        # Validate all input files exist and are non-empty before concat
        valid_paths = []
        for p in track_paths:
            if not os.path.exists(p):
                logger.warning(f"Concat: file missing, skipping: {os.path.basename(p)}")
            elif os.path.getsize(p) == 0:
                logger.warning(f"Concat: file empty, skipping: {os.path.basename(p)}")
            else:
                valid_paths.append(p)

        if not valid_paths:
            logger.error("Concat: no valid files to concatenate")
            return False

        if len(valid_paths) < len(track_paths):
            logger.warning(f"Concat: {len(track_paths) - len(valid_paths)} files skipped (missing/empty)")

        # Build ffmpeg concat list file
        list_path = output_path + ".txt"
        try:
            with open(list_path, "w", encoding="utf-8") as f:
                for p in valid_paths:
                    # ffmpeg concat demuxer: use forward slashes, escape single quotes
                    safe = p.replace("\\", "/").replace("'", "'\\''")
                    f.write(f"file '{safe}'\n")

            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

            cmd = [
                "ffmpeg", "-f", "concat", "-safe", "0",
                "-i", list_path, "-ar", "44100", "-ac", "2", "-ab", "192k", "-y", output_path
            ]
            result = subprocess.run(cmd, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, startupinfo=startupinfo)
            if result.returncode != 0:
                stderr_text = result.stderr.decode(errors='replace')[:500] if result.stderr else ""
                logger.error(f"ffmpeg concat failed (rc={result.returncode}): {stderr_text}")
                return False
            logger.info(f"Concatenated {len(valid_paths)} tracks -> {os.path.basename(output_path)}")
            return True
        except Exception as e:
            logger.error(f"Failed to concatenate tracks: {e}")
            return False
        finally:
            if os.path.exists(list_path):
                try:
                    os.remove(list_path)
                except Exception:
                    pass

    async def _plan_tracklist(self, request, count, brain, artist_names, variation=2, intro_creativity=2, lyrics_density="full", dj_intros=True):
        """Pre-plan all track names, style variations, and DJ intros upfront.

        Args:
            variation: 1=Faithful (stay very close to reference style), 2=Medium, 3=Creative (wide variety)
            intro_creativity: 1=Faithful (standard "Next up: X by Y"), 2=Medium, 3=Creative (fun/personality-driven)
            lyrics_density: "full" (detailed lyrics), "sparse" (minimal lyrics), "none" (instrumental)
            dj_intros: Whether to generate DJ intros (False omits them from planning)
        Returns list of dicts: [{"title": str, "artist": str, "style_hint": str, "dj_intro": str, "lyrics_hint": str}, ...]
        """
        # For >10 tracks, batch planning in groups of 10 with context from previous batches
        if count > 10:
            return await self._plan_tracklist_batched(request, count, brain, artist_names, variation, intro_creativity, lyrics_density, dj_intros)

        return await self._plan_tracklist_single(request, count, brain, artist_names, variation, intro_creativity, lyrics_density, dj_intros=dj_intros)

    async def _plan_tracklist_batched(self, request, count, brain, artist_names, variation, intro_creativity, lyrics_density, dj_intros=True):
        """Plan >10 tracks in batches of 10, each batch aware of previous tracks."""
        all_tracks = []
        remaining = count
        batch_num = 0

        while remaining > 0:
            batch_size = min(10, remaining)
            batch_num += 1

            # Build context from previously planned tracks
            prev_context = ""
            if all_tracks:
                prev_lines = [f"  {t['artist']} - {t['title']} ({t['style_hint'][:40]}...)" for t in all_tracks]
                prev_context = f"\n\nALREADY PLANNED ({len(all_tracks)} tracks):\n" + "\n".join(prev_lines) + "\n\nDo NOT repeat any titles or styles from the above. Build on the progression."

            batch = await self._plan_tracklist_single(
                request, batch_size, brain, artist_names, variation, intro_creativity,
                lyrics_density, prev_context=prev_context, dj_intros=dj_intros
            )
            all_tracks.extend(batch)
            remaining -= batch_size

        return all_tracks

    async def _plan_tracklist_single(self, request, count, brain, artist_names, variation, intro_creativity, lyrics_density, prev_context="", dj_intros=True):
        """Plan up to 10 tracks in a single LLM call."""
        # Style variation guidance based on slider
        variation_guidance = {
            1: ("FAITHFUL mode: Stay VERY close to the original reference style. "
                "Each track should sound like it belongs on the same album as the reference. "
                "Match the exact genre, instrumentation, tempo range, and feel. "
                "Include 3-4 specific keywords per style hint that capture the reference's signature sound."),
            2: ("MEDIUM variation: Keep the core genre and feel but explore different tempos, "
                "energy levels, and sub-genres within that space. "
                "Include 2-3 specific keywords per style hint."),
            3: ("CREATIVE mode: Use the reference as a starting point but explore widely. "
                "Vary genres, tempos, and moods significantly across tracks. "
                "Some tracks can push into adjacent or fusion genres. "
                "Include 2-3 specific keywords per style hint.")
        }
        style_note = variation_guidance.get(variation, variation_guidance[2])

        # Lyrics density guidance
        include_lyrics = lyrics_density != "none"
        lyrics_guidance = {
            "full": "The lyrics hint should describe detailed lyrical content (10-25 words). Stay on theme with the original request.",
            "sparse": "The lyrics hint should describe MINIMAL lyrics — just a few repeated phrases or a hook. Think ambient vocals, sparse singing. Keep hints to 5-10 words.",
            "none": "All tracks are INSTRUMENTAL — no vocals or lyrics.",
        }
        lyrics_note = lyrics_guidance.get(lyrics_density, lyrics_guidance["full"])

        # Build format based on what fields are needed
        # Always include ARTIST | TITLE | STYLE_HINT, optionally DJ_INTRO and LYRICS_HINT
        fields = ["ARTIST", "TITLE", "STYLE_HINT"]
        example_fields_1 = ["Neon Drift", "Midnight Circuit", "dark synthwave, driving bass, 130bpm energy"]
        example_fields_2 = ["Glass Cathedral", "Sunlit Frequencies", "ambient chillwave, soft pads, dreamy"]
        example_fields_3 = ["Neon Drift", "Chrome Horizon", "upbeat retrowave, arpeggiated synths, euphoric"]

        if dj_intros:
            # DJ intro creativity guidance
            intro_guidance = _get_intro_creativity_guidance(intro_creativity)
            fields.append("DJ_INTRO")
            example_fields_1.append("Buckle up, this one hits different after dark.")
            example_fields_2.append("Let's slow it down and ride the frequencies.")
            example_fields_3.append("You wanted energy? Here it is, turned to eleven.")
        else:
            intro_guidance = ""

        if include_lyrics:
            fields.append("LYRICS_HINT")
            example_fields_1.append("A hacker navigating neon-lit virtual reality, searching for freedom in the code.")
            example_fields_2.append("Peaceful morning reflections on a quiet beach, letting go of yesterday.")
            example_fields_3.append("Racing through a futuristic city at night, chasing dreams of electric glory.")

        format_line = " | ".join(fields)
        example_1 = " | ".join(example_fields_1)
        example_2 = " | ".join(example_fields_2)
        example_3 = " | ".join(example_fields_3)

        # Build the description of what to create
        field_desc_parts = ["UNIQUE titles, artist assignments, brief style/mood hints"]
        if dj_intros:
            field_desc_parts.append("a short DJ intro")
        if include_lyrics:
            field_desc_parts.append("a lyrics hint")
        field_desc = ", ".join(field_desc_parts)

        artist_pool = ", ".join(artist_names)
        plan_prompt = [{"role": "system", "content": f"""You are a music producer planning a {count}-track playlist.
Style/vibe: {request}
Available artists: {artist_pool}

{style_note}

Create a tracklist with {field_desc} for each track.
Every title MUST be different. Vary the energy and tempo across tracks while respecting the variation mode above.

IMPORTANT for style hints: Be SPECIFIC. Instead of just "pop" write "bubbly calypso pop, steel drums, 110bpm, major key". Instead of "rock" write "driving garage rock, fuzzy guitars, 140bpm, raw energy". The style hint directly controls the music generator — vague hints produce generic music.

{intro_guidance}

{lyrics_note}{prev_context}

Output EXACTLY {count} lines in this format (one per line, no numbering):
{format_line}

Example output:
{example_1}
{example_2}
{example_3}

Output ONLY the lines, nothing else."""}]

        try:
            raw = await brain.chat_text(plan_prompt, inject_persona=False)
            tracks = []
            seen_titles = set()
            # Determine expected field count based on what we asked for
            expected_fields = 3  # ARTIST | TITLE | STYLE_HINT always present
            field_idx_dj = None
            field_idx_lyrics = None
            if dj_intros:
                field_idx_dj = expected_fields
                expected_fields += 1
            if include_lyrics:
                field_idx_lyrics = expected_fields
                expected_fields += 1

            for line in raw.strip().splitlines():
                line = line.strip()
                if not line or '|' not in line:
                    continue
                parts = [p.strip() for p in line.split('|')]
                if len(parts) < 2:
                    continue
                artist = parts[0]
                title = parts[1]
                style_hint = parts[2] if len(parts) > 2 else request
                dj_intro_val = ""
                lyrics_hint_val = "instrumental, no vocals" if lyrics_density == "none" else ""

                if field_idx_dj is not None and len(parts) > field_idx_dj:
                    dj_intro_val = parts[field_idx_dj]
                if field_idx_lyrics is not None and len(parts) > field_idx_lyrics:
                    lyrics_hint_val = parts[field_idx_lyrics]

                # Fallback: if LLM outputs 5 fields regardless (full format), parse them
                if len(parts) >= 5 and field_idx_dj is None and field_idx_lyrics is None:
                    dj_intro_val = parts[3]
                    lyrics_hint_val = parts[4]
                # Strip numbering artifacts like "1." or "1)"
                title = re.sub(r'^\d+[\.\)]\s*', '', title).strip()
                artist = re.sub(r'^\d+[\.\)]\s*', '', artist).strip()
                if not title or not artist:
                    continue
                # Deduplicate titles
                if title.lower() in seen_titles:
                    title = f"{title} ({len(tracks) + 1})"
                seen_titles.add(title.lower())
                tracks.append({"title": title, "artist": artist, "style_hint": style_hint, "dj_intro": dj_intro_val, "lyrics_hint": lyrics_hint_val})
                if len(tracks) >= count:
                    break

            # Pad if LLM returned too few
            while len(tracks) < count:
                idx = len(tracks) + 1
                artist = random.choice(artist_names) if artist_names else "Amina"
                tracks.append({"title": f"Track {idx}", "artist": artist, "style_hint": request, "dj_intro": "", "lyrics_hint": ""})

            return tracks
        except Exception as e:
            logger.error(f"Tracklist planning failed: {e}")
            # Fallback: generate numbered tracks
            return [
                {"title": f"Track {i+1}", "artist": random.choice(artist_names) if artist_names else "Amina", "style_hint": request, "dj_intro": "", "lyrics_hint": ""}
                for i in range(count)
            ]

    def _deduplicated_path(self, directory, filename):
        """Return a unique file path, appending (2), (3), etc. if name already exists."""
        base, ext = os.path.splitext(filename)
        candidate = os.path.join(directory, filename)
        counter = 2
        while os.path.exists(candidate):
            candidate = os.path.join(directory, f"{base} ({counter}){ext}")
            counter += 1
        return candidate

    async def _generate_dj_intro(self, track_title, track_artist, playlist_dir, track_number, deps, is_first=False, intro_text=None):
        """Generate a short TTS DJ intro for a track. Returns MP3 path or None.

        If intro_text is provided, uses that directly. Otherwise falls back to a default.
        """
        tts_mgr = deps.get('omnivoice_manager')
        if not tts_mgr or not tts_mgr.running:
            logger.warning(f"DJ intro skipped for track {track_number}: OmniVoice TTS not available")
            return None

        if not intro_text:
            # Fallback if no LLM-generated intro was provided
            if is_first:
                intro_text = f"Kicking things off with {track_title} by {track_artist}."
            else:
                intro_text = f"Next up, {track_title} by {track_artist}."
        try:
            tts_url = tts_mgr.get_url()
            def _synth():
                resp = requests.post(f"{tts_url}/generate", json={"text": intro_text}, timeout=120)
                resp.raise_for_status()
                return resp.content
            wav_bytes = await asyncio.to_thread(_synth)
            if not wav_bytes:
                logger.warning(f"DJ intro for track {track_number}: TTS returned empty audio")
                return None
            # Save WAV then convert to MP3 via ffmpeg (match 44100Hz stereo to align with tracks)
            wav_path = os.path.join(playlist_dir, f"_intro_{track_number}.wav")
            mp3_path = os.path.join(playlist_dir, f"_intro_{track_number}.mp3")
            with open(wav_path, 'wb') as f:
                f.write(wav_bytes)

            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            result = subprocess.run(
                ["ffmpeg", "-i", wav_path, "-af", "volume=1.8", "-ar", "44100", "-ac", "2", "-ab", "192k", "-y", mp3_path],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                startupinfo=startupinfo
            )
            if result.returncode != 0:
                logger.warning(f"DJ intro ffmpeg failed for track {track_number}: {result.stderr.decode(errors='replace')[:200]}")
                # Clean up WAV
                try:
                    os.remove(wav_path)
                except Exception:
                    pass
                return None
            # Clean up WAV
            try:
                os.remove(wav_path)
            except Exception:
                pass
            if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 0:
                logger.info(f"🎙️ DJ intro generated for track {track_number}: {os.path.basename(mp3_path)}")
                return mp3_path
            logger.warning(f"DJ intro for track {track_number}: output file missing or empty")
            return None
        except Exception as e:
            logger.warning(f"DJ intro generation failed for track {track_number}: {e}")
            return None

    async def generate_playlist(self, request, count, name, brain, router, deps, source, lyrics_density="full"):
        """Generate a playlist of AI-created songs using the composer.

        Pre-plans all track names/styles upfront for uniqueness, then generates
        each track with the composer. Optionally adds TTS DJ intros between songs.

        Args:
            request: Style/mood description from the user
            count: Number of songs to generate (5-15)
            name: Playlist name (will be auto-generated if empty)
            brain: LLM client
            router: Output router
            deps: Dependency dict (must include 'composer')
            source: 'voice' or 'text'
            lyrics_density: "full" (detailed lyrics), "sparse" (minimal), "none" (instrumental)

        Returns:
            dict with playlist info or error string
        """
        import src.tools.comfyui.comfy_manager as comfy_manager
        from src.interface.server import broadcast_event

        if not deps.get('composer'):
            return "The composer service is offline. Say 'Launch Composer' first."

        count = max(3, min(count, 30))

        # Generate a name if none provided
        if not name:
            name_prompt = [{"role": "system",
                            "content": f"Create a short, creative playlist name (2-4 words) for this music request: '{request}'. Output ONLY the name, nothing else."}]
            try:
                name = (await brain.chat_text(name_prompt, inject_persona=False)).strip().strip('"\'')
            except Exception:
                name = request[:30].title()

        # Sanitize folder name
        safe_name = _sanitize_playlist_name(name, "Generated Playlist")

        # Generate 1-3 artist names for consistency
        artist_prompt = [{"role": "system",
                          "content": f"Create 1-3 fictional artist/band names that fit this music style: '{request}'. Output ONLY the names, comma-separated. Nothing else."}]
        try:
            artist_raw = (await brain.chat_text(artist_prompt, inject_persona=False)).strip().strip('"\'')
            artist_names = [a.strip() for a in artist_raw.split(",") if a.strip()][:3]
        except Exception:
            artist_names = ["Amina"]

        # Pre-plan all tracks upfront for unique names and varied styles
        track_plan = await self._plan_tracklist(request, count, brain, artist_names, lyrics_density=lyrics_density)
        logger.info(f"📋 Tracklist planned: {[f'{t['artist']} - {t['title']}' for t in track_plan]}")

        playlist_dir = os.path.join(self.playlists_dir, safe_name)
        os.makedirs(playlist_dir, exist_ok=True)

        await router.dispatch(
            f"Starting playlist generation: '{safe_name}' — {count} tracks in the style of {request}.",
            mode=source
        )
        await broadcast_event({
            "type": "playlist_progress",
            "playlist": safe_name,
            "current": 0,
            "total": count,
            "status": "starting"
        })

        generated = []
        for i in range(1, count + 1):
            plan = track_plan[i - 1]
            lyrics_line = ""
            if lyrics_density == "none":
                lyrics_line = "\nLYRICS DIRECTION: INSTRUMENTAL — no vocals or lyrics whatsoever."
            elif plan.get('lyrics_hint'):
                lyrics_line = f"\nLYRICS DIRECTION: {plan['lyrics_hint']}"
            lyrics_importance = ""
            if lyrics_density != "none":
                lyrics_importance = (
                    f"IMPORTANT: The lyrics MUST stay on topic with the original request above. "
                    f"Do not drift — every verse should relate to '{request}'.\n"
                )
            track_context = (
                f"Generate track {i} of {count} for a playlist called '{safe_name}'.\n"
                f"ORIGINAL USER REQUEST: {request}\n"
                f"THIS TRACK must be titled '{plan['title']}' by '{plan['artist']}'.\n"
                f"Style direction for this track: {plan['style_hint']}{lyrics_line}\n"
                f"{lyrics_importance}"
                f"Make this track distinct from the others in the playlist while keeping the theme."
            )

            logger.info(f"🎶 Generating track {i}/{count}: {plan['artist']} - {plan['title']}...")
            await broadcast_event({
                "type": "playlist_progress",
                "playlist": safe_name,
                "current": i,
                "total": count,
                "status": "generating",
                "track_title": plan.get("title", ""),
                "track_artist": plan.get("artist", ""),
                "track_style": plan.get("style_hint", ""),
                "track_lyrics": plan.get("lyrics_hint", "")
            })

            result = await comfy_manager.generate_single_track(
                style_context=track_context,
                track_number=i,
                total_tracks=count,
                artist_names=artist_names,
                deps=deps,
                planned_title=plan['title'],
                planned_artist=plan['artist'],
                lyrics_density=lyrics_density
            )

            if result and result.get("path"):
                # Move track into playlist folder with deduplication
                src_path = result["path"]
                fname = os.path.basename(src_path)
                dst_path = self._deduplicated_path(playlist_dir, fname)
                try:
                    shutil.move(src_path, dst_path)
                    result["path"] = dst_path
                    # Carry forward the pre-generated DJ intro from the plan
                    result["dj_intro"] = plan.get("dj_intro", "")
                    generated.append(result)
                    logger.info(f"🎶 Track {i}/{count} done: {os.path.basename(dst_path)}")
                    await broadcast_event({
                        "type": "playlist_progress",
                        "playlist": safe_name,
                        "current": i,
                        "total": count,
                        "status": "track_done",
                        "track_title": plan.get("title", ""),
                        "track_artist": plan.get("artist", "")
                    })
                except Exception as e:
                    logger.error(f"Failed to move track {i}: {e}")
            else:
                logger.warning(f"Track {i}/{count} failed to generate, skipping.")

            # Brief progress update every 3 tracks
            if i % 3 == 0 and i < count:
                await router.dispatch(f"Progress: {i}/{count} tracks complete.", mode=source)

        if not generated:
            await router.dispatch("Playlist generation failed — no tracks were created.", mode=source)
            return "Failed to generate any tracks."

        # Generate DJ intros and interleave with tracks for the full mix
        mix_parts = []
        intro_count = 0
        for idx, track in enumerate(generated):
            intro_path = await self._generate_dj_intro(
                track.get("title", ""), track.get("artist", ""),
                playlist_dir, idx + 1, deps, is_first=(idx == 0),
                intro_text=track.get("dj_intro", "")
            )
            if intro_path:
                mix_parts.append(intro_path)
                intro_count += 1
            mix_parts.append(track["path"])
        logger.info(f"DJ intros: generated {intro_count}/{len(generated)} intros")
        if intro_count == 0:
            logger.warning("All DJ intros failed — check OmniVoice TTS availability")

        # Concatenate all parts (intros + tracks) into one file
        concat_filename = f"{safe_name} (Full Mix).mp3"
        concat_path = os.path.join(playlist_dir, concat_filename)
        concat_ok = self._concatenate_tracks(mix_parts, concat_path)

        # Clean up intro MP3 files
        for f in os.listdir(playlist_dir):
            if f.startswith("_intro_") and f.endswith(".mp3"):
                try:
                    os.remove(os.path.join(playlist_dir, f))
                except Exception:
                    pass

        # Build tracklist and track details for lyrics/style guide
        tracklist = [f"{t['artist']} - {t['title']}" for t in generated]
        track_details = []
        for idx, gen_track in enumerate(generated):
            plan_t = track_plan[idx] if idx < len(track_plan) else {}
            track_details.append({
                "title": gen_track.get("title", ""),
                "artist": gen_track.get("artist", ""),
                "style_hint": plan_t.get("style_hint", ""),
                "lyrics_hint": plan_t.get("lyrics_hint", ""),
            })

        await broadcast_event({
            "type": "playlist_progress",
            "playlist": safe_name,
            "current": count,
            "total": count,
            "status": "complete",
            "track_count": len(generated),
            "tracklist": tracklist,
            "track_details": track_details,
            "download_url": f"/api/playlist_download/{safe_name}/{concat_filename}" if concat_ok else None
        })

        summary = f"Playlist '{safe_name}' complete! {len(generated)}/{count} tracks generated."
        if concat_ok:
            summary += f" Full mix available for download."
        await router.dispatch(summary, mode=source)

        if deps.get('memory') and generated:
            user_id = deps.get('current_user_id', 'Guest')
            titles_str = ", ".join(f"'{t['title']}' by {t['artist']}" for t in generated[:8])
            if len(generated) > 8:
                titles_str += f" (+{len(generated) - 8} more)"
            vibes = "; ".join(dict.fromkeys(
                t.get('style', '').split(',')[0].strip()[:40]
                for t in generated[:6] if t.get('style')
            ))
            mem_text = (f"[Playlist] Composed '{safe_name}' ({len(generated)} tracks). "
                        f"Request: {request[:200]}. "
                        f"Artists: {', '.join(artist_names)}. "
                        f"Tracks: {titles_str}. "
                        f"Vibes: {vibes}.")
            asyncio.ensure_future(deps['memory'].add_turn(user_id, request, mem_text, source="tool"))

        return {
            "name": safe_name,
            "path": playlist_dir,
            "track_count": len(generated),
            "tracklist": tracklist,
            "concat_path": concat_path if concat_ok else None
        }

    async def generate_playlist_from_plan(self, plan, brain, router, deps, source):
        """Generate a playlist from an already-edited track plan (v3 workshop).

        This is the workshop flow: the user has already seen and edited the
        tracklist via the web UI. We skip the LLM planning phase entirely.

        Supports mixed playlists: tracks can be either 'generate' (AI-created via
        ComfyUI) or 'library' (existing songs from the music library). Library
        tracks are copied into the playlist folder. DJ intros are optional.

        Args:
            plan: dict with 'name', 'request', 'artist_names', 'tracks', 'dj_intros' (bool),
                  'lyrics_density' (str, optional)
                  where tracks is a list of {title, artist, style_hint, dj_intro, source?, library_path?}
            brain: LLM client
            router: Output router
            deps: Dependency dict
            source: 'text' (workshop is always web-initiated)
        """
        import src.tools.comfyui.comfy_manager as comfy_manager
        from src.interface.server import broadcast_event

        name = plan.get('name', 'Workshop Playlist')
        request = plan.get('request', '')
        artist_names = plan.get('artist_names', ['Amina'])
        track_plan = plan.get('tracks', [])
        enable_dj_intros = plan.get('dj_intros', True)
        lyrics_density = plan.get('lyrics_density', 'full')
        count = len(track_plan)

        if count < 1:
            return "No tracks in the plan."

        # Check if any tracks need generation (require composer)
        has_generated = any(t.get('source') != 'library' for t in track_plan)
        if has_generated and not deps.get('composer'):
            return "The composer service is offline. Say 'Launch Composer' first."

        safe_name = _sanitize_playlist_name(name, "Workshop Playlist")
        playlist_dir = os.path.join(self.playlists_dir, safe_name)
        try:
            os.makedirs(playlist_dir, exist_ok=True)
        except OSError as e:
            logger.error(f"Failed to create playlist dir '{safe_name}': {e}")
            # Fall back to a generic timestamped name
            safe_name = f"Playlist_{int(time.time())}"
            playlist_dir = os.path.join(self.playlists_dir, safe_name)
            os.makedirs(playlist_dir, exist_ok=True)

        await router.dispatch(
            f"Starting playlist generation: '{safe_name}' — {count} tracks.",
            mode=source
        )
        await broadcast_event({
            "type": "playlist_progress",
            "playlist": safe_name,
            "current": 0,
            "total": count,
            "status": "starting"
        })

        generated = []
        for i in range(1, count + 1):
            plan_track = track_plan[i - 1]
            track_source = plan_track.get('source', 'generate')

            await broadcast_event({
                "type": "playlist_progress",
                "playlist": safe_name,
                "current": i,
                "total": count,
                "status": "generating",
                "track_title": plan_track.get("title", ""),
                "track_artist": plan_track.get("artist", ""),
                "track_style": plan_track.get("style_hint", ""),
                "track_lyrics": plan_track.get("lyrics_hint", "")
            })

            if track_source == 'library':
                # Copy existing library song into playlist folder
                lib_path = plan_track.get('library_path', '')
                if lib_path:
                    # Normalize separators (web sends forward slashes, Windows needs backslashes)
                    lib_path = lib_path.replace("/", os.sep)
                    src_full = os.path.join(self.library_path, lib_path)
                    if os.path.exists(src_full):
                        src_size = os.path.getsize(src_full)
                        if src_size == 0:
                            logger.warning(f"Track {i}/{count}: library file is empty: {lib_path}")
                        else:
                            fname = os.path.basename(src_full)
                            dst_path = self._deduplicated_path(playlist_dir, fname)
                            try:
                                shutil.copy2(src_full, dst_path)
                                # Verify copy succeeded
                                if os.path.exists(dst_path) and os.path.getsize(dst_path) == src_size:
                                    result = {
                                        "path": dst_path,
                                        "title": plan_track.get("title", os.path.splitext(fname)[0]),
                                        "artist": plan_track.get("artist", ""),
                                        "dj_intro": plan_track.get("dj_intro", ""),
                                    }
                                    generated.append(result)
                                    logger.info(f"[Workshop] Track {i}/{count} copied from library: {fname} ({src_size} bytes)")
                                else:
                                    dst_size = os.path.getsize(dst_path) if os.path.exists(dst_path) else 0
                                    logger.error(f"Track {i}/{count}: copy verification failed — src={src_size} dst={dst_size}: {fname}")
                                await broadcast_event({
                                    "type": "playlist_progress",
                                    "playlist": safe_name,
                                    "current": i,
                                    "total": count,
                                    "status": "track_done",
                                    "track_title": plan_track.get("title", ""),
                                    "track_artist": plan_track.get("artist", "")
                                })
                            except Exception as e:
                                logger.error(f"Failed to copy library track {i}: {e}")
                    else:
                        logger.warning(f"Track {i}/{count}: library file not found: {lib_path}")
            else:
                # Generate track via ComfyUI
                lyrics_line = ""
                if lyrics_density == "none":
                    lyrics_line = "\nLYRICS DIRECTION: INSTRUMENTAL — no vocals or lyrics whatsoever."
                elif plan_track.get('lyrics_hint'):
                    lyrics_line = f"\nLYRICS DIRECTION: {plan_track['lyrics_hint']}"
                # Build context prompt — omit placeholder title so LLM generates a creative one
                has_real_title = not re.match(r'^New Track\s*\d*$', plan_track['title'], re.IGNORECASE)
                if has_real_title:
                    title_line = f"THIS TRACK must be titled '{plan_track['title']}' by '{plan_track['artist']}'.\n"
                else:
                    title_line = f"Generate a creative title for this track. The artist is '{plan_track['artist']}'.\n"
                lyrics_importance = ""
                if lyrics_density != "none":
                    lyrics_importance = (
                        f"IMPORTANT: The lyrics MUST stay on topic with the original request above. "
                        f"Do not drift — every verse should relate to '{request}'.\n"
                    )
                track_context = (
                    f"Generate track {i} of {count} for a playlist called '{safe_name}'.\n"
                    f"ORIGINAL USER REQUEST: {request}\n"
                    f"{title_line}"
                    f"Style direction for this track: {plan_track.get('style_hint', request)}{lyrics_line}\n"
                    f"{lyrics_importance}"
                    f"Make this track distinct from the others in the playlist while keeping the theme."
                )

                logger.info(f"[Workshop] Generating track {i}/{count}: {plan_track['artist']} - {plan_track['title']}...")

                # Don't pass generic placeholder titles — let the LLM generate proper names
                p_title = plan_track['title']
                p_artist = plan_track['artist']
                if re.match(r'^New Track\s*\d*$', p_title, re.IGNORECASE):
                    p_title = None
                result = await comfy_manager.generate_single_track(
                    style_context=track_context,
                    track_number=i,
                    total_tracks=count,
                    artist_names=artist_names,
                    deps=deps,
                    planned_title=p_title,
                    planned_artist=p_artist,
                    lyrics_density=lyrics_density
                )

                if result and result.get("path"):
                    src_path = result["path"]
                    fname = os.path.basename(src_path)
                    dst_path = self._deduplicated_path(playlist_dir, fname)
                    try:
                        shutil.move(src_path, dst_path)
                        result["path"] = dst_path
                        result["dj_intro"] = plan_track.get("dj_intro", "")
                        generated.append(result)
                        logger.info(f"[Workshop] Track {i}/{count} done: {os.path.basename(dst_path)}")
                        await broadcast_event({
                            "type": "playlist_progress",
                            "playlist": safe_name,
                            "current": i,
                            "total": count,
                            "status": "track_done",
                            "track_title": plan_track.get("title", ""),
                            "track_artist": plan_track.get("artist", "")
                        })
                    except Exception as e:
                        logger.error(f"Failed to move track {i}: {e}")
                else:
                    logger.warning(f"Track {i}/{count} failed to generate, skipping.")

            if i % 3 == 0 and i < count:
                await router.dispatch(f"Progress: {i}/{count} tracks complete.", mode=source)

        if not generated:
            await router.dispatch("Playlist generation failed — no tracks were created.", mode=source)
            return "Failed to generate any tracks."

        # DJ intros + concatenation (only if enabled)
        mix_parts = []
        if enable_dj_intros:
            intro_count = 0
            for idx, track in enumerate(generated):
                intro_path = await self._generate_dj_intro(
                    track.get("title", ""), track.get("artist", ""),
                    playlist_dir, idx + 1, deps, is_first=(idx == 0),
                    intro_text=track.get("dj_intro", "")
                )
                if intro_path:
                    mix_parts.append(intro_path)
                    intro_count += 1
                mix_parts.append(track["path"])
            logger.info(f"DJ intros: generated {intro_count}/{len(generated)} intros")
            if intro_count == 0:
                logger.warning("All DJ intros failed — check OmniVoice TTS availability")
        else:
            logger.info("DJ intros disabled for this playlist")
            mix_parts = [track["path"] for track in generated]

        concat_filename = f"{safe_name} (Full Mix).mp3"
        concat_path = os.path.join(playlist_dir, concat_filename)
        concat_ok = self._concatenate_tracks(mix_parts, concat_path)

        for f in os.listdir(playlist_dir):
            if f.startswith("_intro_") and f.endswith(".mp3"):
                try:
                    os.remove(os.path.join(playlist_dir, f))
                except Exception:
                    pass

        tracklist = [f"{t['artist']} - {t['title']}" for t in generated]

        # Build track details for lyrics/style guide window
        track_details = []
        for idx, gen_track in enumerate(generated):
            plan_t = track_plan[idx] if idx < len(track_plan) else {}
            track_details.append({
                "title": gen_track.get("title", ""),
                "artist": gen_track.get("artist", ""),
                "style_hint": plan_t.get("style_hint", ""),
                "lyrics_hint": plan_t.get("lyrics_hint", ""),
            })

        await broadcast_event({
            "type": "playlist_progress",
            "playlist": safe_name,
            "current": count,
            "total": count,
            "status": "complete",
            "track_count": len(generated),
            "tracklist": tracklist,
            "track_details": track_details,
            "download_url": f"/api/playlist_download/{safe_name}/{concat_filename}" if concat_ok else None
        })

        summary = f"Playlist '{safe_name}' complete! {len(generated)}/{count} tracks generated."
        if concat_ok:
            summary += f" Full mix available for download."
        await router.dispatch(summary, mode=source)

        if deps and deps.get('memory') and generated:
            user_id = deps.get('current_user_id', 'Guest')
            titles_str = ", ".join(f"'{t['title']}' by {t['artist']}" for t in generated[:8])
            if len(generated) > 8:
                titles_str += f" (+{len(generated) - 8} more)"
            vibes = "; ".join(dict.fromkeys(
                t.get('style', '').split(',')[0].strip()[:40]
                for t in generated[:6] if t.get('style')
            ))
            mem_request = request or name
            mem_text = (f"[Playlist] Composed '{safe_name}' ({len(generated)} tracks). "
                        f"Request: {mem_request[:200]}. "
                        f"Artists: {', '.join(artist_names)}. "
                        f"Tracks: {titles_str}. "
                        f"Vibes: {vibes}.")
            asyncio.ensure_future(deps['memory'].add_turn(user_id, mem_request, mem_text, source="tool"))

        return {
            "name": safe_name,
            "path": playlist_dir,
            "track_count": len(generated),
            "tracklist": tracklist,
            "concat_path": concat_path if concat_ok else None
        }

    async def process_request(self, args, brain, router, source, music_player, deps=None, user=None):
        """Main entry point from the orchestrator.

        Args:
            args: Tool args dict with 'action', 'name', 'description'
            brain: LLM client
            router: Output router for speech
            source: 'voice' or 'text'
            music_player: The MusicPlayer instance
            user: Username for loading per-user settings (lyrics_density, etc.)
        """
        action = args.get('action', 'create')
        name = args.get('name', '')
        description = args.get('description', '')

        if action == 'list':
            playlists = self.list_playlists()
            if not playlists:
                await router.dispatch("You don't have any playlists yet.", mode=source)
                return "No playlists found."
            listing = ", ".join(f"{p['name']} ({p['song_count']} songs)" for p in playlists)
            return f"Your playlists: {listing}"

        elif action == 'play':
            if not name:
                await router.dispatch("Which playlist should I play?", mode=source)
                return "No playlist name provided."

            songs = self.get_playlist_songs(name)
            if songs is None:
                # Fuzzy match
                playlists = self.list_playlists()
                matches = [p['name'] for p in playlists if name.lower() in p['name'].lower()]
                if matches:
                    name = matches[0]
                    songs = self.get_playlist_songs(name)
                else:
                    return f"Couldn't find a playlist called '{name}'."

            if not songs:
                return f"Playlist '{name}' is empty."

            # Shuffle and play through music_player
            random.shuffle(songs)
            playlist_dir = os.path.join(self.playlists_dir, name)

            # Queue up: play first song, set up the rest via radio_queue
            music_player.stop_loop()
            music_player.autoplay_mode = "playlist"
            music_player.radio_queue = []

            # Build local IDs for the playlist songs
            for song in songs:
                song_path = os.path.join(playlist_dir, song)
                # We need to reference these by their playlist path
                music_player.radio_queue.append(f"playlist:{name}/{song}")

            # Play the first one immediately
            first = music_player.radio_queue.pop(0)
            _, rel_path = first.split("playlist:", 1)
            first_path = os.path.join(self.playlists_dir, rel_path)

            import pygame
            try:
                pygame.mixer.music.stop()
                pygame.mixer.music.load(first_path)
                pygame.mixer.music.play()
                music_player.play_start_time = __import__('time').time()
                music_player.current_track_duration = music_player._get_duration(first_path)
                music_player.playback_finish_time = music_player.play_start_time + music_player.current_track_duration - 2
                music_player.is_paused = False
                logger.info(f"Playing playlist '{name}' - {len(songs)} songs shuffled")
            except Exception as e:
                logger.error(f"Failed to start playlist playback: {e}")
                return f"Error playing playlist: {e}"

            await router.dispatch(f"Shuffling playlist {name} with {len(songs)} songs.", mode=source)
            return f"Now playing playlist '{name}' ({len(songs)} songs, shuffled)."

        elif action == 'create':
            if not description:
                return "I need a description of what kind of music to include. Try telling me a genre, mood, or list of songs."

            await router.dispatch(f"Building a playlist based on: {description}", mode=source)

            # Use brain to pick songs
            selected = await self.build_playlist_with_brain(description, brain)

            if not selected:
                return "I couldn't find any matching songs in your library for that request."

            # Generate a name if none provided
            if not name:
                name_prompt = [{
                    "role": "system",
                    "content": f"Create a short, creative playlist name (2-4 words) for this music request: '{description}'. Output ONLY the name, nothing else."
                }]
                try:
                    name = (await brain.chat_text(name_prompt, inject_persona=False)).strip().strip('"\'')
                except Exception:
                    name = description[:30].title()

            result = self.create_playlist(name, selected)
            return f"Created playlist '{result['name']}' with {result['song_count']} songs."

        elif action == 'generate':
            if not description:
                return "I need a style description for the generated playlist. Tell me a genre, mood, or vibe."
            if not deps:
                return "Generation requires active services. Please try again."

            count = args.get('count', 5)
            try:
                count = int(count)
            except (ValueError, TypeError):
                count = 5

            # Load user's lyrics_density preference
            lyrics_density = "full"
            if user:
                try:
                    settings_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", f"settings_{user}.json")
                    if os.path.isfile(settings_path):
                        with open(settings_path, "r", encoding="utf-8") as f:
                            user_settings = json.load(f)
                        lyrics_density = user_settings.get("lyrics_density", "full")
                except Exception:
                    pass

            # Fire-and-forget: runs in background, reports progress via WebSocket
            task = asyncio.create_task(self.generate_playlist(
                request=description, count=count, name=name,
                brain=brain, router=router, deps=deps, source=source,
                lyrics_density=lyrics_density
            ))
            PlaylistManager._background_tasks.add(task)
            task.add_done_callback(PlaylistManager._background_tasks.discard)
            return None  # Avoid double-talk; generate_playlist announces itself

        elif action == 'delete':
            if not name:
                return "Which playlist should I delete?"
            if self.delete_playlist(name):
                return f"Deleted playlist '{name}'."
            return f"Couldn't find playlist '{name}'."

        else:
            return f"Unknown playlist action: {action}"
