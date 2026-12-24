# Full render (`engine/tools/render.py`) and `scenario/audio.json`

```
python engine/tools/render.py --preview            # 540p, fast  -> videos/render/preview_540p.mp4
python engine/tools/render.py                      # full resolution -> videos/render/film_1080p.mp4
python engine/tools/render.py --preview --shot IMG031,IMG032     # only these shots (-> preview_540p_IMG031-IMG032.mp4)
python engine/tools/render.py --preview --scene scene-02         # only this scene
python engine/tools/render.py --audio-only --preview             # only the sound mix (.m4a)
python engine/tools/render.py --report                           # unmapped «صدا:» descriptions + missing sound files, renders nothing
```
Needs Python + Pillow + numpy and ffmpeg (same as the effects preview).

## How it works
1. The shots are the Premiere timeline (story order, length = the voices of the shot, 3 s without voice). A shot uses its clip from `videos/clips/` (newest `IMG###*.mp4`) or its picture. Clips are silent; their sound is never used.
2. Every shot is drawn from its scene.json (kenburns, particles, glass cards...) and encoded to `.kit/render-cache/...` (key = scene + picture/clip + size + length + quality). Same inputs = no work. Changing one shot draws only that shot.
3. The cache clips are joined with ffmpeg: `dissolve` / `dip_to_white` transitions (centred on the cut, the film length does not change) or hard cuts. Without a scene.json the transition is read from the «گذار:» words of the fx line (دیزالو, دیپ به سفید).
4. The sound is mixed separately (fast, never cached) and muxed in.
Limits: during a transition the outgoing/incoming shot holds its first/last frame (motion stops while it dissolves); transitions other than dissolve / dip_to_white / wipe fall back to a dissolve; the music is mixed, not beat-matched.

## scenario/audio.json (every key optional)
```
{
  "music": {
    "main": "main_jellyfish-in-space.mp3",        // one continuous track under the film (file in audio/music/); loops when shorter
    "gain_db": {"alt_eternal-hope.mp3": 2},        // per track, dB: use it to level tracks that are quieter (alt_eternal-hope is ~10 dB quieter)
    "fade_in": 2, "fade_out": 4, "crossfade": 2.5, // seconds
    "duck_db": 12,                                 // how far the music sinks under the narrator (sidechaincompress); about, it depends on how loud the voice is
    "start_shot": null,                            // music starts at this shot (default: 0)
    "sections": [ {"track": "alt_undaunted.mp3", "from_scene": "scene-09", "to_scene": "scene-10"},
                  {"track": "alt_eternal-hope.mp3", "from_scene": "scene-11"} ]   // optional: from_scene|from_shot ... to_scene|to_shot (default: the end); "manual": true (set by the sound panel) is ignored by the render
  },
  "voice_gap_s": 0.6,                              // silence (s) between two narrator lines in one shot, default 0.6; the shot gets longer by the same amount (render and Premiere XML agree)
  "shot_gap_s": 0.8,                              // silence (s) between the last narrator line of a shot and the first of the next, default 0.8; the previous shot gets longer by the same amount (render and Premiere XML agree)
  "voice_db": 0, "sfx_db": -6,                     // base levels
  "dissolve_whoosh": {"file": "whoosh_soft", "gain_db": -10, "offset": -0.15},   // a soft whoosh on every dissolve (null = none)
  "ignore": ["موسیقی", "بدون افکت"],                // fragments that are fine without an sfx (not reported)
  "sfx": { "<Persian keyword>": "file" | {"file": "alert_beep", "gain_db": -4, "offset": 0.5, "at": "start"|"end", "loop": true, "per_callout": true} }
}
```
- Every «صدا: ...» of a shot's fx line is cut at «؛» and split at «،» into fragments; a fragment gets every sfx whose keyword it contains (longest keyword first: «ووش سرعت» wins over «ووش»). Text is normalised (ی/ک forms, no zero-width marks, digits).
- A fragment with no keyword and not in `ignore` is **unmapped**: it is printed after every render (and by `--report`), never an error. A mapped file that is missing from `audio/sfx/` is listed too.
- `loop: true` (wind, underwater_ambience): repeats for the length of the shot with a fade at both ends. `at: "end"`: starts 0.5 s before the shot ends. `offset`: seconds from the start (or from `at`). `per_callout`: one hit at every «ثانیهٔ N» written in the fx line (glass-card / callout times).
- Sfx files are looked up in `audio/sfx/` (name or name.mp3/.wav/.ogg); music in `audio/music/`.

## افکت صوتی روی هر نما (`sfx` در `scene.json`)
Optional list in `scenario/fx/IMG###.scene.json`. A shot that has it (even `[]` = no sound) takes its sfx only from the list and its «صدا:» text is not read; a shot without the key works the old way. The dissolve whoosh is added in both cases. Render and both Premiere exports use the same `plan()`.
```
"sfx": [ {"file": "alert_beep", "at": 2.5, "gain_db": -4, "loop": false, "manual": false} ]
```
`file` = name in `audio/sfx/`; `at` = seconds from the start of this shot (0 or more); `gain_db`, `loop`, `manual` optional (`manual`: the user placed or changed it). An invalid row (empty file, negative `at`, unknown key) is rejected naming the field; a missing file is listed in `missing`.

## Premiere
`premiere_export.py` and `premiere_export.py --fx` add the music (one track, one clip per section) and the sfx (as few tracks as no overlap needs; loops = repeated clips) when `scenario/audio.json` exists. Ducking and crossfades are not written (set the music level in Premiere). Voices stay on their own track per speaker.
