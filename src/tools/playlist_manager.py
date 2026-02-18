import os
import json
import shutil
import logging
import random
import re

logger = logging.getLogger("Amina.Playlist")


class PlaylistManager:
    """Manages playlist creation, listing, and playback from the local music library."""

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
        safe_name = re.sub(r'[<>:"/\\|?*]', '', name).strip()
        if not safe_name:
            safe_name = "New Playlist"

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
            raw = await brain.chat_text(prompt)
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

    async def process_request(self, args, brain, router, source, music_player):
        """Main entry point from the orchestrator.

        Args:
            args: Tool args dict with 'action', 'name', 'description'
            brain: LLM client
            router: Output router for speech
            source: 'voice' or 'text'
            music_player: The MusicPlayer instance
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
                    name = (await brain.chat_text(name_prompt)).strip().strip('"\'')
                except Exception:
                    name = description[:30].title()

            result = self.create_playlist(name, selected)
            return f"Created playlist '{result['name']}' with {result['song_count']} songs."

        elif action == 'delete':
            if not name:
                return "Which playlist should I delete?"
            if self.delete_playlist(name):
                return f"Deleted playlist '{name}'."
            return f"Couldn't find playlist '{name}'."

        else:
            return f"Unknown playlist action: {action}"
