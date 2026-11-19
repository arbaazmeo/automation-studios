# Automation Studios for Google Whisk (browser extension)

Lets the Automation Studios app on **your own computer** make its pictures in **your own
Google Whisk** (your Google sign-in, your plan). It is unofficial: Whisk has no public
connection for other apps, so the extension works the Whisk page the way you would by hand.
Google's terms may not allow automating Whisk and Google can change the page at any time.
Use it only with your own account, at your own risk.

## Install (Chrome or Edge)
1. Open `chrome://extensions` (Edge: `edge://extensions`) and switch on **Developer mode**.
2. Click **Load unpacked** and choose this `extension/whisk` folder.
3. Open <https://labs.google/fx/tools/whisk>, sign in, and **keep that tab open**.
4. In Automation Studios open **Settings → Google Whisk**: it should say
   "Extension connected". Switch on **Use Whisk**.

From then on every picture (Image Studio, "Draw all", Batch & Autopilot) is made by Whisk,
one at a time. Nothing else is used as a backup while it is on.

## If it can't find things on the Whisk page
Click the extension's icon → **Advanced** → **Check the Whisk page**. It lists what it can
see (the prompt box, the Generate button, pictures). If a guess is wrong, paste a CSS
selector in the matching box (prompt box / Generate button / result picture).

## What it sends where
Only this computer: it asks `http://127.0.0.1:7870` (the app) for the next prompt, types it
into the Whisk tab, and sends the finished picture back to the app. It reads nothing else.

## After an update
Run `git pull`, then open `chrome://extensions` and click the **reload** icon (⟳) on this
extension, and reload the Whisk tab. Chrome doesn't pick up changed extension files by itself.

## "No Whisk tab found"
The message lists the Google tabs the extension can see. It looks for a tab on `labs.google`
(Whisk, or Flow). If it says it sees no Google tabs, the Whisk page is in another browser or
profile, or in a private window (switch on "Allow in Incognito" for the extension).
