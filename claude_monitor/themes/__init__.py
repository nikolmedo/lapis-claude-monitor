"""The looks of the monitor. Each theme is a module with:

- `VISIBLE`: how many sessions fit, for scrolling
- `compose(feed, t, scroll=0, now=None)`: the static drawing, as a `Scene`
- `animate(scene, frame=0)`: a canvas with the motion of that frame added

Its name on screen is in the [theme] section of `languages/`.
"""

from . import airport, aquarium, cassette, clean, focus, retro, tech, terminal

THEMES = {"tech": tech, "clean": clean, "terminal": terminal, "retro": retro, "focus": focus,
          "aquarium": aquarium, "airport": airport, "cassette": cassette}
DEFAULT = "tech"
