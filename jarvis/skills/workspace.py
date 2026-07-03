"""
Workspace management — create and clone project directories with scaffolding.

Windows-first with cross-platform support.
"""

import subprocess
import shutil
from pathlib import Path
from typing import Optional

DEFAULT_WORKSPACE_ROOT = Path.home() / "Projects"


def create_workspace(
    name: str,
    template: str = "blank",
    parent_path: Optional[str] = None,
    description: Optional[str] = None,
) -> str:
    """Create a new project workspace directory with optional scaffolding.

    Use this when the user wants to start a new project. Templates provide
    basic starter files so they can start coding immediately.

    Args:
        name: Project name (will be lowercased and hyphenated for directory name)
        template: 'blank', 'python', 'node', 'html', or 'react'
        parent_path: Parent directory (default: ~/Projects)
        description: Optional project description for the README

    Returns:
        Creation confirmation with path and template info.
    """
    if not name or not name.strip():
        return "Error: No workspace name provided."

    name_slug = name.strip().lower().replace(" ", "-").replace("_", "-")
    root = Path(parent_path).resolve() if parent_path else DEFAULT_WORKSPACE_ROOT
    root.mkdir(parents=True, exist_ok=True)

    project_dir = root / name_slug
    if project_dir.exists():
        return f"Error: Directory already exists: {project_dir}"

    try:
        project_dir.mkdir(parents=True)

        if template == "python":
            (project_dir / "main.py").write_text(
                f'"""Main entry point for {name_slug}."""\n\n\n'
                f'def main():\n    print("Hello from {name_slug}!")\n\n\n'
                f'if __name__ == "__main__":\n    main()\n'
            )
            (project_dir / "requirements.txt").write_text("# Project dependencies\n")
            (project_dir / "README.md").write_text(
                f"# {name}\n\n{description or 'A Python project.'}\n"
            )
            subprocess.run(
                ["git", "init"], cwd=str(project_dir),
                capture_output=True, timeout=10
            )

        elif template == "node":
            (project_dir / "index.js").write_text(
                f'console.log("Hello from {name_slug}!");\n'
            )
            (project_dir / "package.json").write_text(
                '{\n  "name": "' + name_slug + '",\n'
                '  "version": "1.0.0",\n'
                '  "description": "' + (description or 'A Node.js project') + '",\n'
                '  "main": "index.js",\n'
                '  "scripts": {\n    "start": "node index.js"\n  }\n}\n'
            )
            (project_dir / "README.md").write_text(
                f"# {name}\n\n{description or 'A Node.js project.'}\n"
            )
            subprocess.run(
                ["git", "init"], cwd=str(project_dir),
                capture_output=True, timeout=10
            )

        elif template == "html":
            (project_dir / "index.html").write_text(
                '<!DOCTYPE html>\n<html lang="en">\n<head>\n'
                '  <meta charset="UTF-8">\n'
                '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
                f'  <title>{name}</title>\n'
                '</head>\n<body>\n'
                f'  <h1>{name}</h1>\n'
                f'  <p>{description or "A new project."}</p>\n'
                '</body>\n</html>\n'
            )
            (project_dir / "README.md").write_text(
                f"# {name}\n\n{description or 'An HTML project.'}\n"
            )

        elif template == "react":
            # Create basic React structure manually (no create-react-app)
            (project_dir / "public").mkdir()
            (project_dir / "src").mkdir()
            (project_dir / "public" / "index.html").write_text(
                '<!DOCTYPE html>\n<html lang="en">\n<head>\n'
                '  <meta charset="UTF-8">\n'
                f'  <title>{name}</title>\n'
                '</head>\n<body>\n'
                '  <div id="root"></div>\n'
                '</body>\n</html>\n'
            )
            (project_dir / "src" / "index.js").write_text(
                'import React from "react";\n'
                'import ReactDOM from "react-dom/client";\n\n'
                f'function App() {{\n  return <h1>{name}</h1>;\n}}\n\n'
                'const root = ReactDOM.createRoot(document.getElementById("root"));\n'
                'root.render(<App />);\n'
            )
            (project_dir / "package.json").write_text(
                '{\n  "name": "' + name_slug + '",\n'
                '  "version": "1.0.0",\n'
                '  "private": true,\n'
                '  "dependencies": {\n    "react": "^18.2.0",\n    "react-dom": "^18.2.0"\n  },\n'
                '  "scripts": {\n    "start": "react-scripts start",\n    "build": "react-scripts build"\n  },\n'
                '  "browserslist": { "production": [">0.2%", "not dead", "not op_mini all"], "development": ["last 1 chrome version"] }\n}\n'
            )
            (project_dir / "README.md").write_text(
                f"# {name}\n\n{description or 'A React project.'}\n\n"
                "## Setup\n```bash\nnpm install\nnpm start\n```\n"
            )
            subprocess.run(
                ["git", "init"], cwd=str(project_dir),
                capture_output=True, timeout=10
            )

        else:  # blank
            (project_dir / "README.md").write_text(
                f"# {name}\n\n{description or 'A new project.'}\n"
            )

        git_msg = " Git initialized." if template in ("python", "node", "react") else ""
        return f"Created workspace: {project_dir}\nTemplate: {template}.{git_msg}"

    except Exception as e:
        # Clean up on failure
        if project_dir.exists():
            shutil.rmtree(project_dir, ignore_errors=True)
        return f"Error creating workspace: {e}"


def clone_workspace(
    repo_url: str,
    target_name: Optional[str] = None,
    parent_path: Optional[str] = None,
) -> str:
    """Clone a Git repository into the workspace directory.

    Use this to pull down existing projects or templates from GitHub.

    Args:
        repo_url: Git repository URL to clone
        target_name: Directory name override (default: derived from repo URL)
        parent_path: Parent directory (default: ~/Projects)

    Returns:
        Clone confirmation with path.
    """
    if not repo_url:
        return "Error: No repository URL provided."

    root = Path(parent_path).resolve() if parent_path else DEFAULT_WORKSPACE_ROOT
    root.mkdir(parents=True, exist_ok=True)

    try:
        cmd = ["git", "clone", repo_url]
        if target_name:
            cmd.append(target_name)
        result = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode == 0:
            target = target_name or repo_url.rstrip("/").split("/")[-1].replace(".git", "")
            return f"Cloned {repo_url} into {root / target}"
        return f"Error cloning: {result.stderr[:500]}"
    except subprocess.TimeoutExpired:
        return "Error: Clone timed out after 5 minutes."
    except FileNotFoundError:
        return "Error: Git not found. Install Git first."
    except Exception as e:
        return f"Error: {e}"
