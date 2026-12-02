# Eco Labs video tools

- `render.py` — draws the 9:16 video frames (pycairo) in the Eco Labs house style and encodes with ffmpeg. Usage: `python3 render.py stills <t1> <t2> ...` to preview frames, `python3 render.py chunks <i> <n>` to render chunk i of n.
- `audio.py` — synthesizes the background instrumental (`music.wav`) and sound effects (`sfx.wav`).

Requirements: `pip install pycairo "geopandas<1.0" pyproj shapely scipy numpy`, ffmpeg, Fira Sans fonts.
Inputs expected in the working folder: `voice.mp3` (narration) and `logo.png`.
