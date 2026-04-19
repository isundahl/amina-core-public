import asyncio
import difflib
import logging
from pathlib import Path
from playwright.async_api import async_playwright

logger = logging.getLogger("Amina.Sandbox")

class SandboxManager:
    def __init__(self, base_dir: str = "data/sandbox", venv_path: str = "venv"):
        self.base_dir = Path(base_dir).resolve()
        self.venv_python = Path(venv_path).resolve() / "Scripts" / "python.exe"
        
        # Ensure the sandbox exists
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _is_safe_path(self, target_path: str) -> bool:
        """Prevents directory traversal attacks (e.g., ../../server.py)."""
        resolved_target = (self.base_dir / target_path).resolve()
        return str(resolved_target).startswith(str(self.base_dir))

    def write_file(self, filename: str, content: str) -> bool:
        """Allows me to write code strictly within the sandbox."""
        if not self._is_safe_path(filename):
            logger.warning(f"Security blocked writing to: {filename}")
            return False

        file_path = self.base_dir / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        return True

    def append_file(self, filename: str, content: str) -> bool:
        """Append content to an existing file in the sandbox, or create it if new."""
        if not self._is_safe_path(filename):
            logger.warning(f"Security blocked appending to: {filename}")
            return False

        file_path = self.base_dir / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "a", encoding="utf-8") as f:
            f.write(content)
        return True

    def edit_file(self, filename: str, old_text: str, new_text: str) -> tuple[bool, str]:
        """Replace a specific string in a file. Returns (success, message).
        The old_text must appear exactly once in the file for a precise edit."""
        if not self._is_safe_path(filename):
            return False, "Security blocked: path violation."

        file_path = self.base_dir / filename
        if not file_path.exists():
            return False, f"File not found: {filename}"

        content = file_path.read_text(encoding="utf-8")
        count = content.count(old_text)
        if count == 0:
            return False, f"old_text not found in {filename}. Use read_file to check the current contents."
        if count > 1:
            return False, f"old_text appears {count} times in {filename}. Provide more surrounding context to make it unique."

        new_content = content.replace(old_text, new_text, 1)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        return True, f"Replaced {len(old_text)} chars with {len(new_text)} chars in {filename}."

    def read_file(self, filename: str) -> str | None:
        """Read a file from the sandbox. Returns None if not found or blocked."""
        if not self._is_safe_path(filename):
            logger.warning(f"Security blocked reading: {filename}")
            return None

        file_path = self.base_dir / filename
        if not file_path.exists():
            return None
        return file_path.read_text(encoding="utf-8")

    def list_files(self, subdir: str = "") -> list[str]:
        """List files in the sandbox (or a subdirectory), relative to base_dir."""
        target = self.base_dir / subdir if subdir else self.base_dir
        if subdir and not self._is_safe_path(subdir):
            return []
        if not target.is_dir():
            return []
        files = []
        for f in sorted(target.rglob("*")):
            if f.is_file():
                files.append(str(f.relative_to(self.base_dir)))
        return files

    async def render_and_screenshot(self, filename: str) -> tuple[str | None, list[str]]:
        """
        Invisibly opens the generated HTML, blocks external networks,
        captures a screenshot, and collects console errors/warnings.
        Returns (screenshot_path, console_errors).
        """
        if not self._is_safe_path(filename):
            logger.warning(f"Security blocked rendering of: {filename}")
            return None, []

        file_path = self.base_dir / filename
        if not file_path.exists():
            return None, []

        console_errors = []

        async with async_playwright() as p:
            # Launch headless chromium
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()

            # Strict Network Isolation
            async def block_external(route, request):
                if request.url.startswith("file://"):
                    await route.continue_()
                else:
                    await route.abort()

            await context.route("**/*", block_external)
            page = await context.new_page()

            # Capture console errors and uncaught exceptions
            page.on("console", lambda msg: console_errors.append(
                f"[{msg.type}] {msg.text}"
            ) if msg.type in ("error", "warning") else None)
            page.on("pageerror", lambda exc: console_errors.append(
                f"[exception] {exc.message}"
            ))

            # Navigate to the local file
            file_uri = f"file:///{file_path.as_posix()}"
            await page.goto(file_uri)

            # Wait for any local scripts to render
            await page.wait_for_timeout(500)

            # Save screenshot to the sandbox
            shot_name = f"{file_path.stem}_render.png"
            shot_path = self.base_dir / shot_name
            await page.screenshot(path=str(shot_path), full_page=True)

            await browser.close()
            return str(shot_path), console_errors

    async def run_python_script(self, filename: str) -> str:
        """Executes a Python script using your cloned venv."""
        if not self._is_safe_path(filename):
            return "Execution Blocked: Path violation."

        script_path = self.base_dir / filename
        if not script_path.exists():
            return "Execution Failed: File not found."

        # Run process securely locked to the sandbox working directory
        process = await asyncio.create_subprocess_exec(
            str(self.venv_python), str(script_path),
            cwd=str(self.base_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        if process.returncode != 0:
            return f"Error:\n{stderr.decode()}"
        return stdout.decode()

    def diff_file(self, filename: str, new_content: str) -> str:
        """Generate a unified diff between current file and new content.
        Returns the diff string, or a message if the file doesn't exist yet."""
        if not self._is_safe_path(filename):
            return "Security blocked: path violation."
        file_path = self.base_dir / filename
        if not file_path.exists():
            return f"(new file — {filename} does not exist yet)"
        old_lines = file_path.read_text(encoding="utf-8").splitlines(keepends=True)
        new_lines = new_content.splitlines(keepends=True)
        diff = difflib.unified_diff(old_lines, new_lines, fromfile=f"a/{filename}", tofile=f"b/{filename}", lineterm="")
        result = "\n".join(diff)
        return result if result else "(no changes)"

    def search_files(self, pattern: str, file_glob: str = "*") -> list[dict]:
        """Search for a text pattern across project files.
        Returns list of {file, line, text} matches (max 50)."""
        import fnmatch
        results = []
        for f in sorted(self.base_dir.rglob("*")):
            if not f.is_file():
                continue
            rel = str(f.relative_to(self.base_dir))
            if not fnmatch.fnmatch(f.name, file_glob):
                continue
            # Skip binary/snapshot files
            if f.suffix in (".png", ".jpg", ".gif", ".ico", ".woff", ".woff2", ".ttf"):
                continue
            try:
                for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if pattern.lower() in line.lower():
                        results.append({"file": rel, "line": i, "text": line.strip()[:200]})
                        if len(results) >= 50:
                            return results
            except Exception:
                continue
        return results

    def delete_file(self, filename: str) -> bool:
        """Delete a file from the sandbox. Returns True on success."""
        if not self._is_safe_path(filename):
            logger.warning(f"Security blocked deleting: {filename}")
            return False
        file_path = self.base_dir / filename
        if not file_path.exists():
            return False
        file_path.unlink()
        return True