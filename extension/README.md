# Browser extension (Chrome, Edge, Brave)

Captures the visible part of the current tab and opens its analysis in ImageContext.

## Install

1. Open `chrome://extensions`, turn on **Developer mode**, choose **Load unpacked** and pick this `extension/` folder.
2. In the app, go to **Settings → API tokens** and create a token.
3. Open the extension's **Settings** (right-click its icon → Options), enter the API server, the app URL and the
   token, then **Save and test**. Chrome asks once for permission to reach that server; the extension can reach
   nothing else.

## Use

Click the icon or press **Alt+Shift+I**, pick a mode, and choose **Capture visible area**. The result opens in a new
tab next to the one you captured.

The token is kept in `chrome.storage.local` for this browser profile only and is sent only to the server you set.
