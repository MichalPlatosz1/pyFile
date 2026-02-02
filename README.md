# SSH File Manager

A terminal-based file manager with SSH support, featuring mouse navigation and file editing capabilities.

## Features

- 🖱️ **Mouse Support**: Click to select, double-click to navigate
- 🌐 **SSH Support**: Connect to remote servers via SSH
- 📁 **Local Mode**: Works perfectly for local file management
- ✏️ **File Editing**: Edit files with your default editor, auto-upload changes for SSH
- 📊 **Split View**: 70% file listing, 30% options panel
- ⌨️ **Keyboard Shortcuts**: Navigate with keyboard or mouse

## Installation

### Quick Start (Recommended)

The `pyfile.sh` script automatically handles the virtual environment for you:

```bash
chmod +x pyfile.sh
./pyfile.sh  # That's it!
```

The script will automatically install missing dependencies on first run.

### Manual Installation

**Important:** You must use a virtual environment on modern Linux systems.

```bash
# 1. Create virtual environment (one time)
python3 -m venv venv

# 2. Activate virtual environment (every time before using)
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the application
python ssh_file_manager.py
```

**Note:** Always activate the virtual environment with `source venv/bin/activate` before running pip commands!

## SSH Configuration (Optional)

For easier SSH connections, create a configuration file:

```bash
./pyfile.sh --create-config
```

This creates `~/.ssh_file_manager.yaml` with example profiles. Edit it to add your servers:

```yaml
ssh_profiles:
  myserver:
    host: example.com
    port: 22
    username: myuser
    key: ~/.ssh/id_rsa

  production:
    host: prod.example.com
    username: admin
    key: ~/.ssh/prod_key
```

Then connect using profile names:

```bash
./pyfile.sh --ssh myserver
```

## Usage

### Local Mode

**Using the launcher script:**

```bash
./pyfile.sh
```

**Or activate venv manually:**

```bash
source venv/bin/activate
python ssh_file_manager.py
```

Start in a specific directory:

```bash
./pyfile.sh --path /path/to/directory
```

### SSH Mode

**Using config profiles (recommended):**

```bash
./pyfile.sh --ssh myserver
```

With password (not recommended):

```bash
./pyfile.sh --ssh-host example.com --ssh-user username --ssh-password yourpassword
```

With SSH key (recommended):

```bash
./pyfile.sh --ssh-host example.com --ssh-user username --ssh-key ~/.ssh/id_rsa
```

With custom port:

```bash
python ssh_file_manager.py --ssh-host example.com --ssh-port 2222 --ssh-user username --ssh-key ~/.ssh/id_rsa
```

## Controls

### Mouse

- **Single Click**: Select file/directory
- **Double Click**: Navigate into directory
- **Click Buttons**: Execute actions (Edit, Delete, etc.)

### Keyboard

- **Arrow Keys**: Navigate file list
- **Enter**: Open directory
- **e**: Edit selected file
- **r**: Refresh file list
- **q**: Quit application

## Options Panel

- **Edit File**: Download (if SSH), open in default editor, upload back (if SSH)
- **Delete**: Delete selected file/directory (with confirmation)
- **New Folder**: Create a new directory
- **Refresh**: Reload directory listing
- **Quit**: Exit the application

## File Editing

When you edit a file:

1. **SSH mode**: File is downloaded to a temporary location
2. Opens in your default editor (`$EDITOR` environment variable, defaults to `nano`)
3. **SSH mode**: After saving and closing, file is automatically uploaded back
4. Temporary file is cleaned up

## Configuration

Set your preferred editor:

```bash
export EDITOR=vim  # or nano, emacs, etc.
```

## Requirements

- Python 3.7+
- textual (TUI framework)
- paramiko (SSH functionality, optional)
- pyyaml (Config file support, optional)

## Notes

- The `..` directory at the top allows you to go back to parent directory
- Hidden files (starting with `.`) are not shown (except `..`)
- File sizes are displayed in human-readable format
- Works entirely in the terminal, no GUI required

## Troubleshooting

If you get "textual library not found":

```bash
pip install textual
```

If SSH doesn't work:

```bash
pip install paramiko
```

## License

Free to use and modify.
