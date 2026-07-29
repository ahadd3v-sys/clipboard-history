# Reddit post draft

Suggested subreddit: r/linuxmint (best fit). Also works on the Linux Mint
forums, r/opensource and r/Python with minor trimming.

Attach `docs/screenshot-popup.png` to the post.

---

**Title:** I got tired of missing Win+V on Mint so I wrote my own clipboard manager

---

Clipboard history is the one Windows feature I actually missed after switching.
Not the taskbar, not the file explorer. Just being able to hit a key and get
back the thing I copied four copies ago.

There are existing clipboard managers for Linux and I tried a handful of them.
Some were fine. None of them fit the way I work, and a couple did the thing
where they technically have the feature but you have to go digging through a
tray menu to reach it. So I wrote one.

Press Ctrl+Alt+V, the history pops up in the corner. Start typing to filter it,
arrow keys to move, Enter drops the entry into whatever window you were in a
second ago. That last part matters more than it sounds. It puts the text back
where your cursor already was instead of just loading the clipboard and making
you paste manually.

You can pin things. Pinned entries sit at the top and never get pushed out,
which is where all my ssh commands and the three API endpoints I can never
remember have ended up living. Images work too, not just text, with thumbnails
in the list.

Some things that came out of building it rather than planning it:

It skips anything your password manager marks as a secret. KeePassXC and
Bitwarden tag those copies with a specific mime type and it ignores them, so
your vault passwords do not silently pile up in a database.

It follows your GTK theme. Light, dark, whatever you are running, it picks it
up, because it is stock GTK widgets with no hardcoded colours anywhere.

History is a plain SQLite file under ~/.local/share. Unencrypted, which you
should know before you run any clipboard manager, mine included. Nothing gets
sent anywhere and there is no telemetry.

Now the parts you will want to know before you install it.

**It is X11 only.** Not out of laziness. Grabbing a global hotkey, reading the
clipboard in the background, and injecting a paste into another window are all
things Wayland deliberately does not let a normal application do. On GNOME you
need a shell extension to do this at all. Mint defaults to X11 so it works out
of the box here, but if you have switched your session to Wayland this will not
work for you and I am not going to pretend otherwise.

**The hotkey is Ctrl+Alt+V, not Super+V.** I wanted Win+V. I spent a genuinely
irritating amount of time trying to make Super+V work before accepting it is
not possible. Cinnamon claims the Super key at a level a regular application
cannot reach, so Super plus anything never arrives. The worst part is that the
X11 call to grab it *succeeds*. It reports success and then simply never fires,
which means an app cannot even detect the failure and fall back to something
else. If you want a different combo, `clipboard-history --hotkey '<Ctrl><Alt>c'`
and it restarts itself.

Install is a .deb on the releases page:

    sudo apt install ./clipboard-history_1.0.1_all.deb

It starts automatically at login after that. Depends on python3-gi, keybinder
and xdotool, all of which apt will pull in.

Source: https://github.com/ahadd3v-sys/clipboard-history

GPL-3. It does what I need it to do, so the things I have not built are mostly
things I do not personally miss. If something obvious is missing for you, say
so and I will look at it.

---

## Notes before posting

- Skim the subreddit rules first. Several Linux subs have specific self
  promotion rules and they change.
- Decide how you want to handle the AI question. The project was built with AI
  assistance, and people sometimes ask. Saying so plainly tends to land better
  than having it come up later.
- Expect these three comments and have answers ready:
  - "Why not CopyQ / GPaste / Diodon?" Honest answer: you tried them, they did
    not fit. No need to claim yours is better.
  - "Wayland?" Covered in the post, but it will still be asked.
  - "Is the history stored in plaintext?" Yes. The README privacy section
    covers where it lives, what is skipped, and how to clear it.
