# Narrated video

A recording walks the reviewer through the evidence step by step. A caption
bar at the bottom of the frame is the narration: the reviewer understands each
step with the sound off.

## Record

- One scenario per video. Its file name and the line above its player in the
  PR body say which assertion it proves.
- Inject a caption bar into the page under test: fixed to the bottom of the
  viewport, full width, high contrast, text at least 20 px. Inject it again
  after every navigation.
- Write one caption per step. Say what happens and what the reviewer should
  notice: "The callback rejects the claim, and no session cookie is set".
- Hold each caption at least 3 seconds, and long enough to read aloud at about
  2.5 words per second. Pause on the screen that proves the assertion.
- Put non-visual proof on screen: the redirect chain with status codes, the
  response header, or a decoded token showing only the fields that matter.
  Keep secrets, tokens, passwords and personal data out of every frame.

A Playwright helper for the caption bar:

```js
async function caption(page, text) {
  await page.evaluate((t) => {
    let bar = document.getElementById('__evidence_caption');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = '__evidence_caption';
      bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:2147483647;' +
        'padding:14px 24px;background:rgba(0,0,0,.85);color:#fff;font:600 22px/1.35 system-ui';
      document.body.appendChild(bar);
    }
    bar.textContent = t;
  }, text);
}
```

## Export

- Convert to H.264 MP4, 1280 px wide, under 10 MB: GitHub's attachment limit
  on free plans.
- Write a sidecar `<video>.captions.json`, an array of
  `{"start": s, "end": s, "text": "..."}`, plus a `.vtt` with the same cues,
  timed to the final file.

## Spoken narration

On macOS, add a voice track with the built-in `say`, so the reviewer can watch
and listen. It needs no install and runs offline.

- Speak each caption from the sidecar: `say -v Samantha -o line-NN.aiff "<text>"`.
  A caption too long to speak in its window gets a shorter `speech` text in the
  sidecar; the caption on screen stays as recorded.
- Measure each clip with `ffprobe`. When a clip is longer than its caption's
  window, render it again with a higher rate (`say -r 220`, at most `-r 240`).
  Still too long: shorten the `speech` text.
- Place every clip at its caption's start and mix them into one AAC track:
  `ffmpeg -i video.mp4 -i line-01.aiff ... -filter_complex
  "[1]adelay=<ms>:all=1[a1];...;[a1][a2]...amix=inputs=N:normalize=0,apad[a]"
  -map 0:v -map "[a]" -c:v copy -c:a aac -shortest narrated.mp4`.
- Without macOS `say`, publish the captioned video silent.

## Check before publishing

Extract frames (`ffmpeg -i <video> -vf fps=1/3 frame-%02d.png`) and look at
them. A black, frozen or caption-less video is not evidence. Confirm that every
caption appears and that no frame shows a secret.

## Blind review

The agent that recorded a video reads its own captions into the frames. Before
publishing, spawn a fresh-context reviewer and give it only the video files,
their caption sidecars and the assertion list, never your account of what the
videos show. It extracts frames at every caption change and one per second, and
listens to the audio track when there is one. It reports, per video, with a
timestamp:

- a frame that is black, frozen, cropped, unreadable or shows a secret;
- a caption that is missing, cut off, covers the proof, or claims something the
  frame does not show;
- a caption that changes before its step happens, or after the next one starts;
- narration that drifts from its caption, is cut off, or overlaps the next line;
- an assertion that no video proves.

Fix every finding, re-record or re-export, and send the fixed files to a new
reviewer. Stop after two rounds and list what remains in the PR body.
