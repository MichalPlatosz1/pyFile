#!/usr/bin/env python3
"""
SSH File Manager - A terminal-based file manager with SSH support
Can be used locally or with SSH connections
"""

import os
import sys
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, List, Tuple, Dict
import argparse

try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False

try:
    from textual.app import App, ComposeResult
    from textual.containers import Container, Horizontal, Vertical, Grid
    from textual.widgets import Header, Footer, Static, ListView, ListItem, Label, Button
    from textual.binding import Binding
    from textual.reactive import reactive
    from textual.screen import Screen, ModalScreen
    from textual import events
    from textual.geometry import Size
except ImportError:
    print("Error: textual library not found. Install it with: pip install textual")
    sys.exit(1)

try:
    import paramiko
    SSH_AVAILABLE = True
except ImportError:
    SSH_AVAILABLE = False
    print("Warning: paramiko not installed. SSH functionality will be disabled.")
    print("Install with: pip install paramiko")


class FileItem(ListItem):
    """Represents a file or directory in the listing"""
    
    can_focus = False
    
    def __init__(self, name: str, is_dir: bool, size: int = 0):
        self.file_name = name
        self.is_directory = is_dir
        self.file_size = size
        
        # Format display
        if is_dir:
            display = f"📁 {name}/"
        else:
            display = f"📄 {name} ({self._format_size(size)})"
        
        label = Label(display)
        label.can_focus = False
        super().__init__(label)
    
    def on_mount(self) -> None:
        """Disable selection when mounted"""
        self.can_focus = False
    
    def _format_size(self, size: int) -> str:
        """Format file size in human-readable format"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.1f}{unit}"
            size /= 1024.0
        return f"{size:.1f}TB"


def detect_available_editors():
    """Detect which editors are available on the system"""
    editors = [
        ("nano", "Nano", None),
        ("vim", "Vim", None),
        ("vi", "Vi", None),
        ("nvim", "Neovim", None),
        ("code", "VS Code", "--wait"),
        ("emacs", "Emacs", None),
        ("gedit", "gedit", None),
        ("kate", "Kate", None),
        ("sublime_text", "Sublime Text", "--wait"),
        ("atom", "Atom", "--wait"),
    ]
    
    available = []
    for cmd, name, flag in editors:
        # Check if command exists
        try:
            result = subprocess.run(["which", cmd], 
                                  capture_output=True, 
                                  text=True, 
                                  timeout=1)
            if result.returncode == 0:
                available.append((cmd, name, flag))
        except:
            pass
    
    # If no editors found, add nano as fallback
    if not available:
        available.append(("nano", "Nano (fallback)", None))
    
    return available


class EditorButton(Button):
    """Button for editor selection"""
    
    def __init__(self, editor_cmd: str, editor_name: str, editor_flag: Optional[str]):
        super().__init__(f"📝 {editor_name}", variant="primary")
        self.editor_cmd = editor_cmd
        self.editor_name = editor_name
        self.editor_flag = editor_flag
        self.can_focus = False


class EditorSelectionScreen(ModalScreen[Tuple[str, str, Optional[str]]]):
    """Modal screen for selecting an editor"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    EditorSelectionScreen {
        align: center middle;
    }
    
    #editor-dialog {
        width: 60;
        height: auto;
        border: thick $accent;
        background: $surface;
        padding: 1;
    }
    
    #editor-title {
        width: 100%;
        text-align: center;
        background: $accent;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #editor-list {
        width: 100%;
        height: auto;
        margin-bottom: 1;
    }
    
    EditorButton {
        width: 100%;
        margin: 1;
    }
    
    #custom-btn {
        width: 100%;
        margin-top: 1;
    }
    """
    
    def __init__(self, available_editors: List[Tuple[str, str, Optional[str]]]):
        super().__init__()
        self.available_editors = available_editors
    
    def compose(self) -> ComposeResult:
        with Container(id="editor-dialog"):
            yield Static("📝 SELECT TEXT EDITOR", id="editor-title")
            with Vertical(id="editor-list"):
                for cmd, name, flag in self.available_editors:
                    yield EditorButton(cmd, name, flag)
                btn = Button("✏️  Custom Command", id="custom-btn", variant="default")
                btn.can_focus = False
                yield btn
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle editor selection"""
        if event.button.id == "custom-btn":
            # For custom command, return a special marker
            self.dismiss(("__custom__", "Custom", None))
        elif isinstance(event.button, EditorButton):
            self.dismiss((event.button.editor_cmd, event.button.editor_name, event.button.editor_flag))
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without selecting"""
        self.dismiss(None)


class CustomEditorScreen(ModalScreen[str]):
    """Modal screen for entering a custom editor command"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    CustomEditorScreen {
        align: center middle;
    }
    
    #custom-dialog {
        width: 60;
        height: auto;
        border: thick $accent;
        background: $surface;
        padding: 2;
    }
    
    #custom-title {
        width: 100%;
        text-align: center;
        background: $accent;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #custom-input {
        width: 100%;
        margin: 1;
    }
    
    #custom-buttons {
        width: 100%;
        height: auto;
        layout: horizontal;
        margin-top: 1;
    }
    
    #custom-buttons Button {
        width: 1fr;
        margin: 0 1;
    }
    """
    
    def compose(self) -> ComposeResult:
        from textual.widgets import Input
        with Container(id="custom-dialog"):
            yield Static("✏️  ENTER EDITOR COMMAND", id="custom-title")
            yield Input(placeholder="e.g., vim, emacs, code", id="custom-input")
            with Horizontal(id="custom-buttons"):
                ok_btn = Button("OK", id="ok-btn", variant="primary")
                ok_btn.can_focus = False
                yield ok_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle OK/Cancel"""
        if event.button.id == "ok-btn":
            from textual.widgets import Input
            input_widget = self.query_one("#custom-input", Input)
            self.dismiss(input_widget.value.strip())
        else:
            self.dismiss("")
    
    def on_input_submitted(self, event) -> None:
        """Handle Enter key in input"""
        self.dismiss(event.value.strip())
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without entering"""
        self.dismiss("")


class ConfirmDeleteScreen(ModalScreen[bool]):
    """Modal screen for confirming file/directory deletion"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    ConfirmDeleteScreen {
        align: center middle;
    }
    
    #confirm-dialog {
        width: 60;
        height: auto;
        border: thick $error;
        background: $surface;
        padding: 2;
    }
    
    #confirm-title {
        width: 100%;
        text-align: center;
        background: $error;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #confirm-message {
        width: 100%;
        text-align: center;
        padding: 1 2;
        margin-bottom: 1;
    }
    
    #confirm-buttons {
        width: 100%;
        height: auto;
        layout: horizontal;
        margin-top: 1;
    }
    
    #confirm-buttons Button {
        width: 1fr;
        margin: 0 1;
    }
    """
    
    def __init__(self, filename: str, is_directory: bool):
        super().__init__()
        self.filename = filename
        self.is_directory = is_directory
    
    def compose(self) -> ComposeResult:
        item_type = "directory" if self.is_directory else "file"
        icon = "📁" if self.is_directory else "📄"
        
        with Container(id="confirm-dialog"):
            yield Static("⚠️  CONFIRM DELETE", id="confirm-title")
            yield Static(
                f"Are you sure you want to delete this {item_type}?\n\n{icon} {self.filename}",
                id="confirm-message"
            )
            with Horizontal(id="confirm-buttons"):
                delete_btn = Button("Delete", id="delete-btn", variant="error")
                delete_btn.can_focus = False
                yield delete_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Delete/Cancel"""
        if event.button.id == "delete-btn":
            self.dismiss(True)
        else:
            self.dismiss(False)
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without deleting"""
        self.dismiss(False)


class NewFolderScreen(ModalScreen[str]):
    """Modal screen for creating a new folder"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    NewFolderScreen {
        align: center middle;
    }
    
    #newfolder-dialog {
        width: 60;
        height: auto;
        border: thick $success;
        background: $surface;
        padding: 2;
    }
    
    #newfolder-title {
        width: 100%;
        text-align: center;
        background: $success;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #newfolder-input {
        width: 100%;
        margin: 1;
    }
    
    #newfolder-buttons {
        width: 100%;
        height: auto;
        layout: horizontal;
        margin-top: 1;
    }
    
    #newfolder-buttons Button {
        width: 1fr;
        margin: 0 1;
    }
    """
    
    def compose(self) -> ComposeResult:
        from textual.widgets import Input
        with Container(id="newfolder-dialog"):
            yield Static("📁 CREATE NEW FOLDER", id="newfolder-title")
            yield Input(placeholder="Enter folder name", id="newfolder-input")
            with Horizontal(id="newfolder-buttons"):
                create_btn = Button("Create", id="create-btn", variant="success")
                create_btn.can_focus = False
                yield create_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Create/Cancel"""
        if event.button.id == "create-btn":
            from textual.widgets import Input
            input_widget = self.query_one("#newfolder-input", Input)
            self.dismiss(input_widget.value.strip())
        else:
            self.dismiss("")
    
    def on_input_submitted(self, event) -> None:
        """Handle Enter key in input"""
        self.dismiss(event.value.strip())
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without creating"""
        self.dismiss("")


class PermissionsScreen(ModalScreen[Optional[int]]):
    """Modal screen for changing file/directory permissions"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    PermissionsScreen {
        align: center middle;
    }
    
    #perms-dialog {
        width: 70;
        height: auto;
        border: thick $warning;
        background: $surface;
        padding: 2;
    }
    
    #perms-title {
        width: 100%;
        text-align: center;
        background: $warning;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #perms-current {
        width: 100%;
        text-align: center;
        padding: 1;
        margin-bottom: 1;
    }
    
    #perms-input {
        width: 100%;
        margin: 1;
    }
    
    #perms-help {
        width: 100%;
        text-align: center;
        color: $text-muted;
        padding: 1;
        margin-bottom: 1;
    }
    
    #perms-buttons {
        width: 100%;
        height: auto;
        layout: horizontal;
        margin-top: 1;
    }
    
    #perms-buttons Button {
        width: 1fr;
        margin: 0 1;
    }
    """
    
    def __init__(self, filename: str, current_perms: int):
        super().__init__()
        self.filename = filename
        self.current_perms = current_perms
    
    def compose(self) -> ComposeResult:
        from textual.widgets import Input
        
        # Convert permissions to octal string
        perms_octal = oct(self.current_perms)[2:]
        perms_readable = self._perms_to_string(self.current_perms)
        
        with Container(id="perms-dialog"):
            yield Static("🔐 CHANGE PERMISSIONS", id="perms-title")
            yield Static(
                f"File: {self.filename}\nCurrent: {perms_octal} ({perms_readable})",
                id="perms-current"
            )
            yield Input(
                placeholder="e.g., 755, 644, 777",
                value=perms_octal,
                id="perms-input"
            )
            yield Static(
                "Common: 755 (rwxr-xr-x), 644 (rw-r--r--), 777 (rwxrwxrwx)",
                id="perms-help"
            )
            with Horizontal(id="perms-buttons"):
                apply_btn = Button("Apply", id="apply-btn", variant="warning")
                apply_btn.can_focus = False
                yield apply_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def _perms_to_string(self, mode: int) -> str:
        """Convert octal permissions to rwx string"""
        result = ""
        for i in range(3):
            shift = (2 - i) * 3
            val = (mode >> shift) & 0o7
            result += "r" if val & 0o4 else "-"
            result += "w" if val & 0o2 else "-"
            result += "x" if val & 0o1 else "-"
        return result
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Apply/Cancel"""
        if event.button.id == "apply-btn":
            from textual.widgets import Input
            input_widget = self.query_one("#perms-input", Input)
            perms_str = input_widget.value.strip()
            
            try:
                # Parse octal permissions
                new_perms = int(perms_str, 8)
                # Validate (0-777 in octal)
                if 0 <= new_perms <= 0o777:
                    self.dismiss(new_perms)
                else:
                    self.dismiss(None)
            except ValueError:
                self.dismiss(None)
        else:
            self.dismiss(None)
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without changing permissions"""
        self.dismiss(None)
    
    def on_input_submitted(self, event) -> None:
        """Handle Enter key in input"""
        try:
            new_perms = int(event.value.strip(), 8)
            if 0 <= new_perms <= 0o777:
                self.dismiss(new_perms)
            else:
                self.dismiss(None)
        except ValueError:
            self.dismiss(None)


class NewFileScreen(ModalScreen[str]):
    """Modal screen for creating a new file"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    NewFileScreen {
        align: center middle;
    }
    
    #newfile-dialog {
        width: 60;
        height: auto;
        border: thick $success;
        background: $surface;
        padding: 2;
    }
    
    #newfile-title {
        width: 100%;
        text-align: center;
        background: $success;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #newfile-input {
        width: 100%;
        margin: 1;
    }
    
    #newfile-buttons {
        width: 100%;
        height: auto;
        layout: horizontal;
        margin-top: 1;
    }
    
    #newfile-buttons Button {
        width: 1fr;
        margin: 0 1;
    }
    """
    
    def compose(self) -> ComposeResult:
        from textual.widgets import Input
        with Container(id="newfile-dialog"):
            yield Static("📄 CREATE NEW FILE", id="newfile-title")
            yield Input(placeholder="Enter file name (e.g., script.py)", id="newfile-input")
            with Horizontal(id="newfile-buttons"):
                create_btn = Button("Create", id="create-btn", variant="success")
                create_btn.can_focus = False
                yield create_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle Create/Cancel"""
        if event.button.id == "create-btn":
            from textual.widgets import Input
            input_widget = self.query_one("#newfile-input", Input)
            self.dismiss(input_widget.value.strip())
        else:
            self.dismiss("")
    
    def on_input_submitted(self, event) -> None:
        """Handle Enter key in input"""
        self.dismiss(event.value.strip())
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without creating"""
        self.dismiss("")


class LocalFileBrowserScreen(ModalScreen[str]):
    """Modal screen for browsing local files to upload"""
    
    BINDINGS = [
        ("escape", "dismiss_modal", "Close"),
    ]
    
    CSS = """
    LocalFileBrowserScreen {
        align: center middle;
    }
    
    #browser-dialog {
        width: 80;
        height: 34;
        border: thick $accent;
        background: $surface;
        padding: 1;
    }
    
    #browser-title {
        width: 100%;
        text-align: center;
        background: $accent;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #browser-path {
        background: $boost;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #browser-list {
        height: 18;
        border: solid $primary;
        margin-bottom: 1;
    }
    
    #browser-buttons {
        width: 100%;
        height: 4;
        align: center middle;
    }
    
    #browser-buttons Button {
        width: auto;
        min-width: 15;
        margin: 0 1;
    }
    """
    
    def __init__(self, start_path: str = None):
        super().__init__()
        self.current_path = start_path or os.getcwd()
        self._last_click_time = 0
        self._last_click_item = None
    
    def compose(self) -> ComposeResult:
        from textual.widgets import ListView, Static
        from textual.containers import Container, Horizontal
        
        with Container(id="browser-dialog"):
            yield Static("📁 SELECT FILE TO UPLOAD", id="browser-title")
            yield Static(f"📂 {self.current_path}", id="browser-path")
            yield ListView(id="browser-list")
            with Horizontal(id="browser-buttons"):
                select_btn = Button("Select", id="select-btn", variant="primary")
                select_btn.can_focus = False
                yield select_btn
                cancel_btn = Button("Cancel", id="cancel-btn", variant="default")
                cancel_btn.can_focus = False
                yield cancel_btn
    
    def on_mount(self) -> None:
        """Populate file list on mount"""
        self.refresh_browser()
    
    def refresh_browser(self) -> None:
        """Refresh the file browser"""
        file_list = self.query_one("#browser-list", ListView)
        path_display = self.query_one("#browser-path", Static)
        file_list.clear()
        
        path_display.update(f"📂 {self.current_path}")
        
        try:
            path_obj = Path(self.current_path)
            
            # Add parent directory
            file_list.append(FileItem("..", True, 0))
            
            # List directory contents
            items = []
            for item in path_obj.iterdir():
                try:
                    is_dir = item.is_dir()
                    size = item.stat().st_size if not is_dir else 0
                    items.append((item.name, is_dir, size))
                except (PermissionError, OSError):
                    continue
            
            # Sort: directories first, then by name
            items.sort(key=lambda x: (not x[1], x[0].lower()))
            
            for name, is_dir, size in items:
                file_list.append(FileItem(name, is_dir, size))
        except Exception:
            pass
    
    def on_list_view_selected(self, event: ListView.Selected) -> None:
        """Handle file selection (single click)"""
        # Stop event from bubbling to parent FileManager
        event.stop()
        
        if isinstance(event.item, FileItem):
            # Check for double-click
            import time
            current_time = time.time()
            if (current_time - self._last_click_time < 0.8 and 
                self._last_click_item == event.item.file_name):
                # Double-click detected
                if event.item.is_directory:
                    # Navigate to directory
                    if event.item.file_name == "..":
                        self.current_path = str(Path(self.current_path).parent)
                    else:
                        self.current_path = str(Path(self.current_path) / event.item.file_name)
                    self.refresh_browser()
                else:
                    # Double-click on file - select and upload
                    file_path = str(Path(self.current_path) / event.item.file_name)
                    self.dismiss(file_path)
                self._last_click_time = 0
                self._last_click_item = None
                return
            
            # Store click info for double-click detection
            self._last_click_time = current_time
            self._last_click_item = event.item.file_name
    
    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button presses"""
        if event.button.id == "select-btn":
            # Get selected item
            file_list = self.query_one("#browser-list", ListView)
            if file_list.index is not None and file_list.index >= 0:
                item = file_list.children[file_list.index]
                if isinstance(item, FileItem) and not item.is_directory and item.file_name != "..":
                    file_path = str(Path(self.current_path) / item.file_name)
                    self.dismiss(file_path)
                    return
            self.dismiss("")
        else:
            self.dismiss("")
    
    def action_dismiss_modal(self) -> None:
        """Close the modal without selecting"""
        self.dismiss("")


def show_editor_menu(available_editors):
    """Show a beautiful editor selection menu"""
    print("\n" + "="*60)
    print("  📝  SELECT TEXT EDITOR")
    print("="*60)
    
    for idx, (cmd, name, flag) in enumerate(available_editors, 1):
        print(f"  [{idx}]  {name:<20} ({cmd})")
    
    print(f"  [0]  Custom command")
    print("="*60)
    
    choice = input(f"\n➤ Enter choice [1-{len(available_editors)}] or 0 for custom [default: 1]: ").strip()
    
    if not choice or choice == "1":
        return available_editors[0] if available_editors else None
    
    try:
        choice_num = int(choice)
        if choice_num == 0:
            print("="*60)
            custom = input("➤ Enter editor command: ").strip()
            print("="*60)
            return (custom, custom, None) if custom else None
        elif 1 <= choice_num <= len(available_editors):
            return available_editors[choice_num - 1]
    except ValueError:
        pass
    
    return available_editors[0] if available_editors else None


class FileManagerConnection:
    """Handles file operations for both local and SSH connections"""
    
    def __init__(self, ssh_host: Optional[str] = None, ssh_port: int = 22,
                 ssh_username: Optional[str] = None, ssh_password: Optional[str] = None,
                 ssh_key_path: Optional[str] = None):
        self.is_ssh = ssh_host is not None
        self.ssh_client = None
        self.sftp = None
        self._dir_cache = {}  # Cache for directory listings
        self._cache_timeout = 5  # Cache validity in seconds
        import time
        self._time_module = time
        
        if self.is_ssh:
            if not SSH_AVAILABLE:
                raise RuntimeError("SSH requested but paramiko is not installed")
            
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            try:
                if ssh_key_path:
                    self.ssh_client.connect(
                        ssh_host,
                        port=ssh_port,
                        username=ssh_username,
                        key_filename=ssh_key_path
                    )
                else:
                    self.ssh_client.connect(
                        ssh_host,
                        port=ssh_port,
                        username=ssh_username,
                        password=ssh_password
                    )
                self.sftp = self.ssh_client.open_sftp()
            except Exception as e:
                raise RuntimeError(f"SSH connection failed: {e}")
    
    def clear_cache(self, path: Optional[str] = None):
        """Clear directory cache for a specific path or all paths"""
        if path:
            self._dir_cache.pop(path, None)
        else:
            self._dir_cache.clear()
    
    def list_directory(self, path: str, use_cache: bool = True) -> List[Tuple[str, bool, int]]:
        """List directory contents. Returns list of (name, is_dir, size) tuples"""
        # Check cache first for SSH connections
        if self.is_ssh and use_cache and path in self._dir_cache:
            cached_time, cached_data = self._dir_cache[path]
            if self._time_module.time() - cached_time < self._cache_timeout:
                return cached_data
        
        if self.is_ssh:
            try:
                import stat
                # Get directory listing with attributes in one call
                attrs = self.sftp.listdir_attr(path)
                
                items = []
                for attr in attrs:
                    is_dir = stat.S_ISDIR(attr.st_mode)
                    size = attr.st_size if not is_dir else 0
                    items.append((attr.filename, is_dir, size))
                
                result = sorted(items, key=lambda x: (not x[1], x[0].lower()))
                
                # Cache the result
                if use_cache:
                    self._dir_cache[path] = (self._time_module.time(), result)
                
                return result
            except RuntimeError:
                raise
            except Exception as e:
                raise RuntimeError(f"Cannot access '{path}': {e}")
        else:
            try:
                path_obj = Path(path)
                
                # Check if path exists
                if not path_obj.exists():
                    raise RuntimeError(f"Path '{path}' does not exist")
                
                # Check if it's a directory (not following symlinks if broken)
                if not path_obj.is_dir():
                    raise RuntimeError(f"'{path}' is not a directory")
                
                items = []
                for item in path_obj.iterdir():
                    try:
                        is_dir = item.is_dir()
                        size = item.stat().st_size if not is_dir else 0
                        items.append((item.name, is_dir, size))
                    except (PermissionError, OSError):
                        # Skip files we can't access (broken symlinks, permission issues)
                        continue
                return sorted(items, key=lambda x: (not x[1], x[0].lower()))
            except RuntimeError:
                raise
            except Exception as e:
                raise RuntimeError(f"Cannot access '{path}': {e}")
    
    def is_directory(self, path: str) -> bool:
        """Check if path is a directory"""
        if self.is_ssh:
            try:
                import stat
                # Use lstat instead of stat to avoid following symlinks
                attr = self.sftp.lstat(path)
                return stat.S_ISDIR(attr.st_mode)
            except:
                return False
        else:
            try:
                path_obj = Path(path)
                # exists() returns False for broken symlinks
                if not path_obj.exists():
                    return False
                # is_dir() should work now that we know it exists
                return path_obj.is_dir()
            except:
                return False
    
    def download_file(self, remote_path: str, local_path: str):
        """Download file from SSH or copy locally"""
        if self.is_ssh:
            self.sftp.get(remote_path, local_path)
        else:
            import shutil
            shutil.copy2(remote_path, local_path)
    
    def upload_file(self, local_path: str, remote_path: str):
        """Upload file to SSH or copy locally"""
        parent_dir = os.path.dirname(remote_path) if self.is_ssh else str(Path(remote_path).parent)
        
        if self.is_ssh:
            self.sftp.put(local_path, remote_path)
        else:
            import shutil
            shutil.copy2(local_path, remote_path)
        
        # Clear cache for parent directory since file list changed
        self.clear_cache(parent_dir)
    
    def delete_file(self, path: str):
        """Delete a file"""
        parent_dir = os.path.dirname(path) if self.is_ssh else str(Path(path).parent)
        
        if self.is_ssh:
            self.sftp.remove(path)
        else:
            os.remove(path)
        
        # Clear cache for parent directory
        self.clear_cache(parent_dir)
    
    def delete_directory(self, path: str):
        """Delete a directory"""
        parent_dir = os.path.dirname(path) if self.is_ssh else str(Path(path).parent)
        
        if self.is_ssh:
            self.sftp.rmdir(path)
        else:
            os.rmdir(path)
        
        # Clear cache for parent directory
        self.clear_cache(parent_dir)
    
    def create_directory(self, path: str):
        """Create a directory"""
        parent_dir = os.path.dirname(path) if self.is_ssh else str(Path(path).parent)
        
        if self.is_ssh:
            self.sftp.mkdir(path)
        else:
            os.mkdir(path)
        
        # Clear cache for parent directory
        self.clear_cache(parent_dir)
    
    def get_absolute_path(self, path: str) -> str:
        """Get absolute path"""
        if self.is_ssh:
            return self.sftp.normalize(path)
        else:
            return str(Path(path).resolve())
    
    def change_permissions(self, path: str, mode: int):
        """Change file/directory permissions"""
        if self.is_ssh:
            self.sftp.chmod(path, mode)
        else:
            os.chmod(path, mode)
    
    def get_permissions(self, path: str) -> int:
        """Get file/directory permissions"""
        if self.is_ssh:
            import stat
            attr = self.sftp.stat(path)
            return stat.S_IMODE(attr.st_mode)
        else:
            return os.stat(path).st_mode & 0o777
    
    def close(self):
        """Close the connection"""
        if self.sftp:
            self.sftp.close()
        if self.ssh_client:
            self.ssh_client.close()


class OptionsPanel(Vertical):
    """Right panel showing available options"""
    
    def compose(self) -> ComposeResult:
        yield Static("Options", id="options-title")
        edit_btn = Button("Edit File", id="btn-edit", variant="primary")
        edit_btn.can_focus = False
        yield edit_btn
        delete_btn = Button("Delete", id="btn-delete", variant="error")
        delete_btn.can_focus = False
        yield delete_btn
        chmod_btn = Button("Permissions", id="btn-chmod", variant="warning")
        chmod_btn.can_focus = False
        yield chmod_btn
        download_btn = Button("Download", id="btn-download", variant="default")
        download_btn.can_focus = False
        yield download_btn
        upload_btn = Button("Upload", id="btn-upload", variant="default")
        upload_btn.can_focus = False
        yield upload_btn
        newfile_btn = Button("New File", id="btn-newfile", variant="success")
        newfile_btn.can_focus = False
        yield newfile_btn
        mkdir_btn = Button("New Folder", id="btn-mkdir", variant="success")
        mkdir_btn.can_focus = False
        yield mkdir_btn
        hidden_btn = Button("Toggle Hidden", id="btn-hidden")
        hidden_btn.can_focus = False
        yield hidden_btn
        refresh_btn = Button("Refresh", id="btn-refresh")
        refresh_btn.can_focus = False
        yield refresh_btn
        quit_btn = Button("Quit", id="btn-quit")
        quit_btn.can_focus = False
        yield quit_btn


class FileListView(ListView):
    """Custom ListView for file listing with mouse support"""
    can_focus = False


class FileManager(App):
    """Main File Manager Application"""
    
    CSS = """
    Screen {
        layout: horizontal;
    }
    
    #file-panel {
        width: 70%;
        min-width: 40;
        border: solid green;
        padding: 1;
    }
    
    #options-panel {
        width: 30%;
        min-width: 20;
        max-width: 40;
        border: solid blue;
        padding: 1;
        overflow-y: auto;
    }
    
    #current-path {
        background: $boost;
        color: $text;
        padding: 1;
        margin-bottom: 1;
    }
    
    #options-title {
        background: $boost;
        text-align: center;
        padding: 1;
        margin-bottom: 1;
    }
    
    #options-panel Button {
        width: 100%;
        margin-bottom: 0;
        min-height: 3;
    }
    
    /* Compact buttons on small screens */
    #options-panel.compact Button {
        min-height: 1;
        padding: 0 1;
    }
    
    Button {
        width: 100%;
        margin-bottom: 1;
    }
    
    FileListView {
        height: 100%;
    }
    
    Static {
        overflow-x: hidden;
        overflow-y: hidden;
    }
    """
    
    BINDINGS = [
        Binding("q", "quit", "Quit", show=True),
        Binding("r", "refresh", "Refresh", show=True),
        Binding("e", "edit", "Edit", show=True),
    ]
    
    current_path = reactive("~")
    selected_file = reactive("")
    show_hidden = reactive(False)
    terminal_size = reactive(Size(80, 24))
    
    def __init__(self, connection: FileManagerConnection, start_path: str = "~"):
        super().__init__()
        self.connection = connection
        if start_path == "~":
            start_path = os.path.expanduser("~") if not connection.is_ssh else "."
        self.current_path = self.connection.get_absolute_path(start_path)
        self.selected_file = ""
    
    def watch_size(self, size: Size) -> None:
        """Respond to terminal size changes"""
        self.terminal_size = size
        
        # Adjust panel widths based on terminal width
        file_panel = self.query_one("#file-panel")
        options_panel = self.query_one("#options-panel")
        
        width = size.width
        
        if width < 80:
            # Small screen: 60/40 split, give more space to options
            file_panel.styles.width = "60%"
            options_panel.styles.width = "40%"
        elif width < 120:
            # Medium screen: standard 70/30
            file_panel.styles.width = "70%"
            options_panel.styles.width = "30%"
        else:
            # Large screen: 75/25, maximize file list
            file_panel.styles.width = "75%"
            options_panel.styles.width = "25%"
        
        # Add compact class for small heights
        if size.height < 30:
            options_panel.add_class("compact")
        else:
            options_panel.remove_class("compact")
    
    def compose(self) -> ComposeResult:
        yield Header()
        
        with Horizontal():
            with Vertical(id="file-panel"):
                yield Static(self.current_path, id="current-path")
                yield FileListView(id="file-list")
            
            yield OptionsPanel(id="options-panel")
        
        yield Footer()
    
    def on_mount(self) -> None:
        """Called when app starts"""
        self.refresh_file_list()
    
    def refresh_file_list(self):
        """Refresh the file listing"""
        file_list = self.query_one("#file-list", FileListView)
        file_list.clear()
        
        # Update path display
        path_display = self.query_one("#current-path", Static)
        path_display.update(f"📂 {self.current_path}")
        
        try:
            # Add parent directory option
            file_list.append(FileItem("..", True, 0))
            
            # Get directory contents
            items = self.connection.list_directory(self.current_path)
            
            # Add all items
            for name, is_dir, size in items:
                # Show hidden files only if toggle is on
                if self.show_hidden or not name.startswith('.'):
                    file_list.append(FileItem(name, is_dir, size))
        
        except Exception as e:
            # Show error in the file list
            self.notify(f"Error listing directory: {e}", severity="error", timeout=10)
    
    def on_list_view_selected(self, event: ListView.Selected) -> None:
        """Handle item selection (single click)"""
        # Only handle events from the main file list, not from modal screens
        if event.list_view.id != "file-list":
            return
        
        if isinstance(event.item, FileItem):
            self.selected_file = event.item.file_name
    
    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        """Handle item highlight (mouse hover or keyboard navigation)"""
        # Only handle events from the main file list
        if event.list_view.id != "file-list":
            return
        if event.item and isinstance(event.item, FileItem):
            self.selected_file = event.item.file_name
    
    async def navigate_to(self, name: str):
        """Navigate to a directory"""
        if name == "..":
            # Go to parent directory
            if self.connection.is_ssh:
                new_path = os.path.dirname(self.current_path)
                if not new_path:
                    new_path = "/"
            else:
                new_path = str(Path(self.current_path).parent)
        else:
            # Go to subdirectory
            if self.connection.is_ssh:
                new_path = os.path.join(self.current_path, name)
            else:
                new_path = str(Path(self.current_path) / name)
        
        try:
            new_path = self.connection.get_absolute_path(new_path)
            
            # For SSH, try listing with cache disabled to get fresh data
            # For local, check if directory first (faster)
            if not self.connection.is_ssh:
                if not self.connection.is_directory(new_path):
                    return
            
            # This will throw if not accessible or not a directory
            self.connection.list_directory(new_path, use_cache=False)
            self.current_path = new_path
            self.refresh_file_list()
            
            # Prefetch parent directory for faster ".." navigation (SSH only)
            if self.connection.is_ssh and new_path != "/":
                parent = os.path.dirname(new_path)
                if parent:
                    try:
                        # Prefetch in background using threading
                        import threading
                        threading.Thread(
                            target=lambda: self.connection.list_directory(parent, use_cache=True),
                            daemon=True
                        ).start()
                    except:
                        pass
        except Exception as e:
            # Cannot access - silently return
            pass
    
    # Handle mouse clicks on list items
    async def on_click(self, event: events.Click) -> None:
        """Handle click events for double-click detection"""
        # Get the widget under the mouse
        widget, _ = self.get_widget_at(event.screen_x, event.screen_y)
        
        # Check if it's a FileItem or its child (allow clicking anywhere on the line)
        file_item = None
        if isinstance(widget, FileItem):
            file_item = widget
        elif isinstance(widget, Label) and isinstance(widget.parent, FileItem):
            file_item = widget.parent
        
        if file_item:
            # Only handle clicks from the main file list, not from modals
            # Check if the FileItem is a child of the main file-list ListView
            parent = file_item.parent
            if not parent or not hasattr(parent, 'id') or parent.id != "file-list":
                return
            
            # Check for double-click (clicks within 800ms)
            if hasattr(self, '_last_click_time') and hasattr(self, '_last_click_item'):
                import time
                current_time = time.time()
                if (current_time - self._last_click_time < 0.8 and 
                    self._last_click_item == file_item.file_name):
                    # Double-click detected
                    if file_item.is_directory:
                        await self.navigate_to(file_item.file_name)
                    else:
                        # Double-click on file - edit it
                        self.selected_file = file_item.file_name
                        self.run_worker(self.action_edit())
                    self._last_click_time = 0
                    self._last_click_item = None
                    return
            
            # Store click info for double-click detection
            import time
            self._last_click_time = time.time()
            self._last_click_item = file_item.file_name
    
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button presses"""
        button_id = event.button.id
        
        if button_id == "btn-edit":
            self.run_worker(self.action_edit())
        elif button_id == "btn-delete":
            self.run_worker(self.action_delete())
        elif button_id == "btn-newfile":
            self.run_worker(self.action_newfile())
        elif button_id == "btn-mkdir":
            self.run_worker(self.action_mkdir())
        elif button_id == "btn-chmod":
            self.run_worker(self.action_chmod())
        elif button_id == "btn-download":
            self.run_worker(self.action_download())
        elif button_id == "btn-upload":
            self.run_worker(self.action_upload())
        elif button_id == "btn-hidden":
            self.action_toggle_hidden()
        elif button_id == "btn-refresh":
            self.action_refresh()
        elif button_id == "btn-quit":
            self.action_quit()
    
    async def action_edit(self) -> None:
        """Edit the selected file"""
        if not self.selected_file or self.selected_file == "..":
            return
        
        # Check if it's a file
        file_list = self.query_one("#file-list", FileListView)
        selected_item = None
        for item in file_list.children:
            if isinstance(item, FileItem) and item.file_name == self.selected_file:
                selected_item = item
                break
        
        if not selected_item or selected_item.is_directory:
            return
        
        # Get full path
        if self.connection.is_ssh:
            remote_path = os.path.join(self.current_path, self.selected_file)
        else:
            remote_path = str(Path(self.current_path) / self.selected_file)
        
        # Detect available editors
        available_editors = detect_available_editors()
        
        # Show editor selection modal
        result = await self.push_screen_wait(EditorSelectionScreen(available_editors))
        
        if not result:
            return
        
        editor_cmd, editor_name, editor_flag = result
        
        # Handle custom editor
        if editor_cmd == "__custom__":
            custom_cmd = await self.push_screen_wait(CustomEditorScreen())
            if not custom_cmd:
                return
            editor_cmd = custom_cmd
            editor_flag = None
        
        try:
            # Create temporary file
            with tempfile.NamedTemporaryFile(mode='w', delete=False, 
                                            suffix=f"_{self.selected_file}") as tmp:
                tmp_path = tmp.name
            
            # Download file
            self.connection.download_file(remote_path, tmp_path)
            
            # Suspend the app to open editor
            with self.suspend():
                # Open file with selected editor
                cmd_args = [editor_cmd]
                if editor_flag:
                    cmd_args.append(editor_flag)
                cmd_args.append(tmp_path)
                subprocess.run(cmd_args)
            
            # Upload file back
            self.connection.upload_file(tmp_path, remote_path)
            
            # Clean up
            os.unlink(tmp_path)
            
            self.refresh_file_list()
        
        except Exception as e:
            # Error editing file - clean up temp file
            if 'tmp_path' in locals() and os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    async def action_delete(self) -> None:
        """Delete the selected file or directory"""
        if not self.selected_file or self.selected_file == "..":
            return
        
        # Find the selected item to check if it's a directory
        file_list = self.query_one("#file-list", FileListView)
        selected_item = None
        for item in file_list.children:
            if isinstance(item, FileItem) and item.file_name == self.selected_file:
                selected_item = item
                break
        
        if not selected_item:
            return
        
        # Show confirmation dialog
        confirmed = await self.push_screen_wait(
            ConfirmDeleteScreen(self.selected_file, selected_item.is_directory)
        )
        
        if not confirmed:
            return
        
        # Get full path
        if self.connection.is_ssh:
            target_path = os.path.join(self.current_path, self.selected_file)
        else:
            target_path = str(Path(self.current_path) / self.selected_file)
        
        try:
            # Delete the file or directory
            if selected_item.is_directory:
                self.connection.delete_directory(target_path)
            else:
                self.connection.delete_file(target_path)
            
            # Refresh the file list
            self.refresh_file_list()
        except Exception as e:
            # Silently fail - could add error modal here if needed
            pass
    
    async def action_newfile(self) -> None:
        """Create a new file"""
        # Show new file dialog
        file_name = await self.push_screen_wait(NewFileScreen())
        
        if not file_name:
            return
        
        # Get full path for new file
        if self.connection.is_ssh:
            new_file_path = os.path.join(self.current_path, file_name)
        else:
            new_file_path = str(Path(self.current_path) / file_name)
        
        try:
            # Create an empty file
            with tempfile.NamedTemporaryFile(mode='w', delete=False) as tmp:
                tmp_path = tmp.name
                # Write empty content
                tmp.write("")
            
            # Upload/copy the empty file
            self.connection.upload_file(tmp_path, new_file_path)
            
            # Clean up temp file
            os.unlink(tmp_path)
            
            # Refresh the file list
            self.refresh_file_list()
            
            # Optionally open the file for editing
            self.selected_file = file_name
            await self.action_edit()
        except Exception as e:
            # Silently fail - clean up temp file if exists
            if 'tmp_path' in locals() and os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    async def action_mkdir(self) -> None:
        """Create a new directory"""
        # Show new folder dialog
        folder_name = await self.push_screen_wait(NewFolderScreen())
        
        if not folder_name:
            return
        
        # Get full path for new folder
        if self.connection.is_ssh:
            new_folder_path = os.path.join(self.current_path, folder_name)
        else:
            new_folder_path = str(Path(self.current_path) / folder_name)
        
        try:
            # Create the directory
            self.connection.create_directory(new_folder_path)
            
            # Refresh the file list
            self.refresh_file_list()
        except Exception as e:
            # Silently fail - could add error modal here if needed
            pass
    
    async def action_chmod(self) -> None:
        """Change file/directory permissions"""
        if not self.selected_file or self.selected_file == "..":
            return
        
        # Get full path
        if self.connection.is_ssh:
            target_path = os.path.join(self.current_path, self.selected_file)
        else:
            target_path = str(Path(self.current_path) / self.selected_file)
        
        try:
            # Get current permissions
            current_perms = self.connection.get_permissions(target_path)
            
            # Show permissions dialog
            new_perms = await self.push_screen_wait(
                PermissionsScreen(self.selected_file, current_perms)
            )
            
            if new_perms is None:
                return
            
            # Apply new permissions
            self.connection.change_permissions(target_path, new_perms)
            
            # Refresh the file list
            self.refresh_file_list()
        except Exception as e:
            # Silently fail
            pass
    
    async def action_download(self) -> None:
        """Download the selected file to ~/Downloads"""
        if not self.connection.is_ssh:
            self.notify("Download is only available in SSH mode", severity="warning")
            return
        
        if not self.selected_file or self.selected_file == "..":
            self.notify("Please select a file to download", severity="warning")
            return
        
        # Check if it's a file (not directory)
        file_list = self.query_one("#file-list", FileListView)
        selected_item = None
        for item in file_list.children:
            if isinstance(item, FileItem) and item.file_name == self.selected_file:
                selected_item = item
                break
        
        if not selected_item or selected_item.is_directory:
            self.notify("Cannot download directories", severity="warning")
            return
        
        try:
            # Get remote file path
            remote_path = os.path.join(self.current_path, self.selected_file)
            
            # Create Downloads directory if it doesn't exist
            downloads_dir = Path.home() / "Downloads"
            downloads_dir.mkdir(exist_ok=True)
            
            # Get local file path
            local_path = downloads_dir / self.selected_file
            
            # Check if file already exists
            if local_path.exists():
                # Add timestamp to filename
                import time
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                stem = local_path.stem
                suffix = local_path.suffix
                local_path = downloads_dir / f"{stem}_{timestamp}{suffix}"
            
            # Download the file
            self.notify(f"Downloading {self.selected_file}...", severity="information")
            self.connection.download_file(remote_path, str(local_path))
            self.notify(f"Downloaded to {local_path}", severity="information")
            
        except Exception as e:
            self.notify(f"Error downloading file: {e}", severity="error")
    
    async def action_upload(self) -> None:
        """Upload a file from local system to remote server"""
        if not self.connection.is_ssh:
            self.notify("Upload is only available in SSH mode", severity="warning")
            return
        
        try:
            # Show file browser to select file (start from current directory)
            local_file_path = await self.push_screen_wait(LocalFileBrowserScreen(os.getcwd()))
            
            if not local_file_path:
                return
            
            # Verify file exists
            local_path = Path(local_file_path)
            if not local_path.exists() or not local_path.is_file():
                self.notify("Selected file does not exist", severity="error")
                return
            
            # Get remote path (upload to current directory)
            remote_file_path = os.path.join(self.current_path, local_path.name)
            
            # Check if file already exists on remote
            try:
                self.connection.sftp.stat(remote_file_path)
                # File exists - notify user
                self.notify(f"File {local_path.name} already exists on remote, overwriting...", severity="warning")
            except:
                pass
            
            # Upload the file
            self.notify(f"Uploading {local_path.name}...", severity="information")
            self.connection.upload_file(str(local_path), remote_file_path)
            self.notify(f"Uploaded {local_path.name} successfully", severity="information")
            
            # Refresh file list to show the new file
            self.refresh_file_list()
            
        except Exception as e:
            self.notify(f"Error uploading file: {e}", severity="error")
    
    def action_toggle_hidden(self) -> None:
        """Toggle showing hidden files"""
        self.show_hidden = not self.show_hidden
        self.refresh_file_list()
    
    def action_refresh(self) -> None:
        """Refresh the file list"""
        self.refresh_file_list()
    
    def action_quit(self) -> None:
        """Quit the application"""
        self.connection.close()
        self.exit()


def load_ssh_config(config_path: Optional[str] = None) -> Dict[str, dict]:
    """Load SSH configuration from YAML file"""
    if not YAML_AVAILABLE:
        return {}
    
    if config_path is None:
        # Default config location
        config_path = os.path.expanduser("~/.ssh_file_manager.yaml")
    
    if not os.path.exists(config_path):
        return {}
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
            return config.get('ssh_profiles', {}) if config else {}
    except Exception as e:
        print(f"Warning: Failed to load config from {config_path}: {e}")
        return {}


def create_example_config():
    """Create an example configuration file"""
    config_path = os.path.expanduser("~/.ssh_file_manager.yaml")
    
    if os.path.exists(config_path):
        print(f"Config file already exists at {config_path}")
        return
    
    example_config = """# SSH File Manager Configuration
# Define SSH connection profiles here

ssh_profiles:
  myserver:
    host: example.com
    port: 22
    username: myuser
    key: ~/.ssh/id_rsa
    # password: mypassword  # Not recommended, use SSH keys instead
  
  production:
    host: prod.example.com
    port: 2222
    username: admin
    key: ~/.ssh/prod_key
  
  staging:
    host: staging.example.com
    username: developer
    password: changeme  # Use SSH keys in production!

# Usage: ./run.sh --ssh myserver
"""
    
    try:
        with open(config_path, 'w') as f:
            f.write(example_config)
        print(f"Example config created at {config_path}")
        print("Edit this file to add your SSH profiles.")
    except Exception as e:
        print(f"Error creating config file: {e}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="SSH File Manager - Terminal file manager with SSH support",
        epilog="Use --create-config to generate an example configuration file"
    )
    parser.add_argument("--ssh", help="SSH profile name from config file")
    parser.add_argument("--ssh-host", help="SSH host to connect to")
    parser.add_argument("--ssh-port", type=int, default=22, help="SSH port (default: 22)")
    parser.add_argument("--ssh-user", help="SSH username")
    parser.add_argument("--ssh-password", help="SSH password (not recommended, use key instead)")
    parser.add_argument("--ssh-key", help="Path to SSH private key file")
    parser.add_argument("--config", help="Path to config file (default: ~/.ssh_file_manager.yaml)")
    parser.add_argument("--create-config", action="store_true", help="Create example config file and exit")
    parser.add_argument("--path", default=".", help="Starting path (default: current directory)")
    
    args = parser.parse_args()
    
    # Handle config creation
    if args.create_config:
        if not YAML_AVAILABLE:
            print("Error: PyYAML not installed. Install with: pip install pyyaml")
            sys.exit(1)
        create_example_config()
        sys.exit(0)
    
    # Determine SSH connection parameters
    ssh_host = args.ssh_host
    ssh_port = args.ssh_port
    ssh_user = args.ssh_user
    ssh_password = args.ssh_password
    ssh_key = args.ssh_key
    
    # Load from profile if specified
    if args.ssh:
        if not YAML_AVAILABLE:
            print("Error: PyYAML not installed. Install with: pip install pyyaml")
            print("Cannot use SSH profiles without PyYAML.")
            sys.exit(1)
        
        config = load_ssh_config(args.config)
        if args.ssh not in config:
            print(f"Error: SSH profile '{args.ssh}' not found in config")
            print(f"Available profiles: {', '.join(config.keys()) if config else 'none'}")
            print(f"Use --create-config to create an example configuration file")
            sys.exit(1)
        
        profile = config[args.ssh]
        ssh_host = profile.get('host')
        ssh_port = profile.get('port', 22)
        ssh_user = profile.get('username')
        ssh_password = profile.get('password')
        ssh_key = profile.get('key')
        
        if ssh_key:
            ssh_key = os.path.expanduser(ssh_key)
    
    try:
        # Create connection
        connection = FileManagerConnection(
            ssh_host=ssh_host,
            ssh_port=ssh_port,
            ssh_username=ssh_user,
            ssh_password=ssh_password,
            ssh_key_path=ssh_key
        )
        
        # Run the app
        app = FileManager(connection, args.path)
        app.run()
    
    except KeyboardInterrupt:
        print("\nExiting...")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
