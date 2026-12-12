# Desktop shortcut (macOS)

`imagecontext-capture.sh` lets you drag a box around anything on screen, analyses it, and opens the result.

## Set up

```bash
mkdir -p ~/.config/imagecontext
cat > ~/.config/imagecontext/config <<'CONF'
IMAGECONTEXT_API_URL=http://localhost:8000
IMAGECONTEXT_APP_URL=http://localhost:5173
IMAGECONTEXT_TOKEN=ick_your_token_here
CONF
chmod 600 ~/.config/imagecontext/config
```

Create the token in the app under **Settings → API tokens**. Without sign-in turned on (local dev), the token can be
left empty.

## Bind it to a key

1. Open **Shortcuts**, make a new shortcut, add **Run Shell Script**, and set it to the full path of
   `imagecontext-capture.sh`.
2. In the shortcut's details, choose **Add Keyboard Shortcut** (for example ⌃⌥⌘I).
3. The first run asks for **Screen Recording** permission for Shortcuts.

## Options

```text
--window          click a window instead of dragging a box
--file shot.png   analyse an existing image
--mode diagram    auto | ui | diagram | document | chart | general
--no-open         print the result URL instead of opening it
```

On Linux the script works with `--file` (pair it with your screenshot tool) and opens results with `xdg-open`.
