"""Speech core: text in, voice out (D-016).

Language packs, pronunciation, phonemes, synthesis and playback. It knows nothing about
Claude, the HTTP server or where text comes from; one rule only: the last text wins
(a new text interrupts the one being spoken). Queues and priorities belong to layers
built on top (the app's is `alaud.service`).
"""
