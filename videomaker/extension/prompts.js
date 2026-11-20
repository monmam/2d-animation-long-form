// Prompt templates sent to the selected web assistant. Each demands machine-readable output that app.js validates.
export const TARGET = {
  short: { words: 300, range: "250-340", min: 200, max: 380, label: "about 2 minutes" },
  long: { words: 1350, range: "1200-1500", min: 1050, max: 1650, label: "8 to 10 minutes" },
};

const STYLE = `The channel makes 2D ink-line animated "money stories on paper": true, well-documented stories about scams, business blunders, financial history and clever tricks, told with dry humour and a twist. Narration is English only.`;
const VISUAL_STYLE = `VISUAL DIRECTION: use the local skill and example as a production method, never as source artwork. Draw an original ink-line documentary with original characters, locations, props, typography and music. Use round-headed puppet characters with compact bodies, consistent dark outlines and expressive faces. Light scenes from believable visible sources; night can be deep navy with restrained warm practical lamps, but keep faces and set detail readable, and use daylight when the story calls for it. Build each shot as a directed beat: an observable character or prop action, a camera choice, a clear foreground/midground/background, and a purposeful edit. The background alone is not the scene. Favor purposeful establishing views, two-person coverage, close-up reactions, top-down evidence/table inserts, maps when geography matters, a chapter card at a real story turn, and a callback ending. Keep the same geography and character screen positions during a conversation; on a return to a location, vary camera framing and action, not location facts. Give props and graphics a story reason. Animate gestures, walking, reveals, reactions and camera moves with restrained overshoot; do not repeat a generic idle pose. Use original music and sparse, event-matched effects. Never reproduce the example's Paris, Eiffel Tower, 1925 room, characters, exact shot order, lettering, frame composition, melody or sound cues.`;

export function topics(fmt, avoid = [], count = 5, focus = "") {
  return `${STYLE}
${focus ? `Focus this batch on ${focus}.\n` : ""}Suggest ${count} different topics for a ${TARGET[fmt].label} video. Each must be a TRUE story that can be told with 2-3 simple cartoon characters.
${avoid.length ? "Do not repeat these: " + avoid.join("; ") + "\n" : ""}Reply with ONLY one JSON object, no code fence, no commentary:
{"topics":[{"title":"...","hook":"one sentence that makes people curious","era":"place and year","fact_checks":["specific claims the creator must verify before publishing"]}]}`;
}

const TOPIC_BATCH_FOCI = [
  "financial scams, frauds, and stolen fortunes",
  "corporate mistakes, failed products, and business blunders",
  "unusual market events, speculative booms, and clever money schemes",
];

export function topicBatches(fmt, avoid = []) {
  return TOPIC_BATCH_FOCI.map((focus) => topics(fmt, avoid, 2, focus));
}

export function script(fmt, topic) {
  const t = TARGET[fmt];
  const chapters = fmt === "short" ? "2 or 3 short chapters" : "5 to 7 chapters";
  const skits = fmt === "short" ? "at least 2" : "one about every 30 seconds of video (roughly every 75 spoken words)";
  return `${STYLE}
Write the narration for a ${t.label} video (${t.range} words, about ${t.words}; the voice speaks about 150 words per minute) on this topic: "${topic}".
Follow this recipe exactly:
1. LENGTH: aim for ${t.words} words. The app requires ${t.min}-${t.max} whitespace-separated tokens in the script, including chapter markers and speaker names. Count the complete script and revise it before replying if it falls outside ${t.range} words. Keep sentences short and conversational.
2. COLD OPEN: start in the middle of the action (a moment, a sound, a line of dialogue), not with background or "Today we talk about".
3. THE STRANGE PART: within the first 60 words include a sentence that begins "Here's the strange part" (or "Here is the strange part").
4. STAKES AND PROMISE: right after, say what is at risk, then promise the viewer what they will see, for example "By the end, you will know exactly how he did it."
5. CHAPTERS: ${chapters}. Put each chapter title alone on its own line as [CHAPTER: Title], two to four words, for example [CHAPTER: The Idea], [CHAPTER: The Pitch], [CHAPTER: The Twist]. These marker lines are the only headings; never write headings, labels or stage directions inside the spoken text.
6. DIALOGUE SKITS: ${skits}, a short two-character exchange of 3 to 6 lines written as NAME: line (use the same two names inside one skit, max 3 named characters in the whole video besides the narrator). Everything else is narrator.
7. NUMBERS: spell numbers and years the way they are spoken. Every big number gets an everyday comparison right after it (for example "that is about a year of a normal salary").
8. ENDING: a callback to the cold open (repeat its image or line with the new meaning), then one last teaser sentence that makes people want the next story.
9. FACTS: only include facts you are confident are true; put anything uncertain in facts_to_verify. Original characters only; historical people may be named in narration.
10. ASCII punctuation only.
Reply with ONLY one JSON object, no code fence, no commentary. Inside the "script" string use \n for line breaks:
{"title":"working title","youtube_title":"under 70 characters","description":"2-3 sentences + 3 hashtags","script":"the full narration, paragraphs separated by blank lines","facts_to_verify":["..."]}`;
}

export function resizeScript(fmt, draft, count) {
  const t = TARGET[fmt];
  const direction = count > t.max
    ? "Cut repetition, filler, and secondary details."
    : "Add context using only facts already in the draft.";
  return `Revise the script in the JSON below. The app counted ${count} words and requires ${t.min}-${t.max}. Aim for ${t.words} words. Count every whitespace-separated token in the script including chapter markers and speaker names.
${direction} Preserve the main story, key facts, chapter markers, dialogue format, and ending. Use English narration. Return only JSON with a single "script" field.
${JSON.stringify({ script: draft })}`;
}

export function project(fmt, scriptText, title, errors = null, aspect = "landscape") {
  return `Convert this narration into a JSON project for an animation tool.
${VISUAL_STYLE}
${errors ? "Your previous JSON failed validation. Fix ALL of these and return the COMPLETE corrected JSON object (title, narrator, voices, cast, ALL shots, needs_scenes), never a fragment:\n- " + errors.join("\n- ") + "\n\n" : ""}Title: ${title}
Format: ${fmt} (${TARGET[fmt].range} spoken words in total; keep the script's wording).

SCHEMA (all text English, ASCII punctuation only):
{
 "title": "...",
 "narrator": "narrator",
 "voices": {"narrator":"narrator", "<speaker>":"heart|sarah|emma|george|puck|fenrir|lewis|fable"},
 "cast": {"<speaker>": {"look":"POPPY|SAGE|COBALT|PLUM|SUNNY|TEAL|WORKER|FARMER|CLERK|LADY|BANKER|BUYER" (give every speaker a different look; optional "override":{"suit":[r,g,b],"hair_col":[r,g,b],"skin":[r,g,b],"tie":[r,g,b]} (colours as [r,g,b] numbers, never #hex) to tell similar people apart), "x": 400-1500, "face": -0.7..0.7, "hat": true|false}},
 "shots": [
  {"kind":"scene","set":"office|sky|flat", "chars":["<speaker>",...], "visual_action":"walk|open|point|present|inspect|write|hand_over|turn|react|listen|talk|stamp", "action_actor":"<speaker>", "tag":"place and year (optional)", "time_of_day":"day|dawn|dusk|night", "transition":"cut|whip (optional)", "name":"lower-third name (optional)", "sub":"lower-third subtitle (optional)", "pop":"short punchy text (optional)", "stamp":"SOLD (optional)", "push":0.07, "cam":"establish|portrait|follow|snap|dolly|stamp|reveal|tension|closeup (optional)", "fx":["flash","shake"] (optional), "sfx":["whoosh","paper","marker","pop","ping","stamp","cash","train","shutter","impact"] (optional), "ending":"polaroid" (last scene shot only), "payoff":"4 to 8 word handwritten punchline (with ending)",
   "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"map","route":["Paris","Vienna","Rome"], "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"insert","prop":"newspaper|document|cash|tag","headline":"3 to 7 words printed on the prop","chars":[], "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"card","lines":[{"who":"narrator","text":"chapter title or punchline"}]}
 ],
 "needs_scenes": [{"name":"<new set name>","description":"what the background shows"}]   // only if you use a set other than office/sky/flat
}
RULES:
${aspect === "portrait" ? '- PORTRAIT COMPOSITION: output is 1080x1920. Scene artwork still uses a 1920x1080 world. The camera views a central 608-pixel-wide strip at zoom 1. Compose important action around world x=960, y=540. Keep two-person staging within x=800-1120 and stage group scenes in depth. camera_path zooms above 1 narrow the view further. Keep props and their movement inside the viewport. Describe portrait composition in every needs_scenes description.' : ''}
- CAPTIONS: set "captions":true on each scene, insert and map shot for short white outlined caption groups. Keep the narration verbatim. The renderer derives groups from the spoken line and its measured duration. Leave word_times absent unless genuine audio word timestamps are available; do not invent exact speech timings.
- OBJECT COVERAGE: when narration explains a moving part, assign a named "prop_motion" track to the scene shot and describe that same prop name in needs_scenes.description. Each track is {"start":0.8,"duration":1.2,"from":[0,0,0,1],"to":[180,0,25,1]} where the four values are translation x/y in pixels, rotation in degrees, scale. Track time is seconds since shot start. Show input, moving part, contact and consequence as successive beats.
- CAMERA TARGET: for an object approach or reveal, optionally set "camera_path":{"start":0,"duration":2,"from":[960,540,1],"to":[1200,620,2]}. Points are world x/y pixels and zoom (1-4), not screen coordinates. Keep important objects away from the scene edges because framing is clamped to the canvas. Use a stable path for mechanism explanations.
- CAST AND VOICE: give each speaking character a "voice_profile" of "female" or "male" in cast. Use heart, sarah, or emma for female characters, including LADY. Keep each character's voice consistent across all shots.
- STORYBOARD: every scene shot with characters must have a visual_action and an action_actor chosen from its chars; the renderer animates that action. Only the first, brief establishing view may omit both while showing the location. Stage visible decisions and consequences. Each beat must show a meaningful new action or reaction, not just a crop of an idle character. Establish geography briefly, then show the evidence and result. Keep dialogue geography and character screen positions consistent.
- CAST PRESENCE: a scene shot is a visual scene, not just a background plate. The very first scene shot may be a brief empty establishing view, but every later narrative scene shot must include at least one appropriate character in the chars field, even when the line is spoken by the narrator. Use the relevant cast member as a listener, worker, buyer, official, or witness doing a visible action that fits the line. Do not leave consecutive scene shots with empty chars; reserve empty cast for map, insert, and card shots.
- LIGHT AND TIME: set time_of_day explicitly on every scene shot: choose "day", "dawn", "dusk" or "night" from the story; when time is unstated, choose readable neutral daylight. Keep time and light direction consistent when returning to the same place. Build a motivated key light from a visible lamp, window, screen, fire, or sun; add a softer fill and a restrained rim so faces and hands read against the set. Preserve shadow detail; avoid a large featureless glow or crushing the whole scene into navy. For daylight, draw a directional patch or soft window beam, not a giant opaque oval. For night, put a small bright source at the visible lamp and keep its pool localized.
- ON-SCREEN TEXT: show a short place/year tag on first arrival and a lower-third only on a character's first introduction. Use one primary text element per beat. Reserve pops and stamps for consequential numbers or outcomes; avoid repeating whole narration lines. Props should carry text when it belongs on the object.
- SHOT RHYTHM: target 18-24 shots for a Short and 65-90 for a Long; usually 3-7 seconds per visual beat. Group adjacent narration sentences when they describe the same action. Split when the place, speaker reaction, evidence, or consequence changes. Keep every sentence exactly once and in order.
- Shots of 1-2 lines, each line one sentence of at most 25 words. Keep the narration's wording; do not drop or add sentences.
- Open with a scene shot (use a tag). Every "[CHAPTER: Title]" marker in the narration becomes a "card" shot (black card with white text) with that title (marker text is not spoken twice; the card line is the title). Also end with a card for the last teaser line.
- Keep every NAME: exchange in the same set with the same two characters in "chars" and stable screen positions. Establish the pair, then alternate speaker close-ups and listener reactions as the conversation turns. An insert may show an object they handle without moving the encounter. Change locations only when the story moves; when narration explicitly moves to or names a different city, agency, company or room, cut to that matching set instead of reusing the opening background.
- CAMERA (you are the director; choose per shot from what the sentence DOES, never repeat the same mode on adjacent coverage): "establish" = brief wide geography with a character beginning the action; "portrait" = thinking or confession; "follow" = two-person dialogue with a glide to the speaker; "snap" = a surprising fact; "reveal" = start on evidence and pull back; "tension" = risk building; "stamp" = physical verdict; "closeup" = emotional reaction; "dolly" = calm movement through a set. Use closeup about once in 6 shots, never consecutively. Use flash or shake only when the event motivates it.
- EDITS: use clean cuts for most adjacent coverage; use transition="whip" only for a meaningful location shift or reveal. Match whoosh to an actual whip; use a quiet cut when the camera changes angle in one room. Do not repeat the same set + camera + action combination in consecutive shots.
- MAPS: when the story travels (a journey, a trade route, money moving between places) use a "map" kind shot with "route" = 2 to 4 real place names (ASCII, at most 18 chars each); a dotted route draws between them. Needs no set, no chars; at most 2 per video, never first, never two in a row.
- INSERTS: about one shot in six (at least 2 in a long video) is a close-up "insert" kind shot of a prop the sentence is about: a newspaper headline, a document, cash, a price tag. Give it "prop" and a short "headline" (the key fact or number, ASCII, at most 7 words); a red marker circles it. Inserts need no set, no chars; never two in a row; never the first shot.
- POLAROID ENDING: on the LAST scene shot before the final card set "ending":"polaroid" and "payoff" (a wry 4-8 word line). The camera flashes, freezes into a tilted polaroid, a red marker circles the first character in "chars" (put the main character first) and the payoff is handwritten under it. Use it once per video.
- For a "pop" or "stamp", set "emphasis_line" to the 1-based index of the matching spoken line in that shot and "emphasis_fraction" to where the key word lands within it (0 at the start, 1 at the end). Use one emphasis per shot. Leave a pause for the viewer to read it.
- SOUND DESIGN: add at most one or two "sfx" cues per shot, only when they match a visible action. Use "whoosh" for a deliberate scene transition, "paper" for a document/newspaper reveal, "marker" for a drawn circle or underline, "pop" for a short on-screen callout, "ping" for a map marker landing, "stamp" for a physical verdict/seal, "cash" for money changing hands, "train" only when a train is actually shown moving, "shutter" for a photo freeze, and "impact" for a meaningful slam. The music bed continues underneath and ducks under narration; do not add sound cues to every line or use generic effects without a visible cause. Keep cards quiet unless the story beat needs a cue.
- LOCATIONS (important): the built-in sets are NOT generic. "office" is a 1920s Paris hotel room with a calendar reading 1925 and the Eiffel Tower in the window. "sky" is the Eiffel Tower at night over Paris. Use office or sky ONLY if this story really happens in Paris around 1925. For every other story invent a set name for each real location and era (for example farm_1869, courtroom, harbor, bank_lobby, street_market), list each custom name exactly once in "needs_scenes" with a one-sentence description that states the place, the year and what is visible, and use that exact name in every matching shot's "set". Use lowercase snake_case names made only of letters, digits and underscores, no more than 64 characters. Do not invent alternate names for the same location. Plan distinct sets around real story beats (typically 4 to 6 for a short and 6 to 10 for a long). Stay in each set as long as needed and return when the action does. Do NOT use "flat". Put any word, stamp or number on top of a real location set.
- MANDATORY SCENE COUNT: A short project must use at least 4 distinct custom scene set names; a long project must use at least 6. A different custom set means a different background function and one entry in needs_scenes. The validator rejects projects below these minimums. Do not repeat one background name for separate locations in the story.
- Reply with ONLY one syntactically valid, complete JSON object, with no code fence, no commentary, and no text before or after it. Include the complete shots array and needs_scenes; never stop mid-object.

NARRATION:
${scriptText}`;
}

export function reviseProject(fmt, scriptText, title, currentProject, feedback) {
  return `Revise this animation project after a visual review. Return the COMPLETE corrected JSON object, including title, narrator, voices, cast, all shots, and needs_scenes.
${VISUAL_STYLE}
Title: ${title}
Format: ${fmt}. The approved narration is fixed. Keep every existing line's who and text exactly unchanged, in the same order; do not add, remove, rewrite, or shorten narration.
Apply the user's visual feedback throughout the shot plan. Keep the same story, characters, and timeline unless a visual correction requires a camera, shot kind, set, or staging change. Update needs_scenes descriptions for any background that must be redrawn.
User feedback: ${feedback}

APPROVED NARRATION:
${scriptText}

CURRENT PROJECT JSON:
${JSON.stringify(currentProject)}

Reply with ONLY one complete JSON object, no code fence or commentary.`;
}

export function scene(name, description, feedback = "", retryError = "", aspect = "landscape") {
  return `Write one original Python background-drawing function for this skia-python animation tool at 1920x1080. Treat the skill and sample files as production-method references only. Do not copy their scene designs, characters, props, typography, framing, shot order, or audio. The background must make this exact place recognizable through its architecture, period materials, depth, and 3-5 story-relevant objects. Use a restrained ink outline and a deliberate foreground, midground, and background. Leave the middle band readable for the characters. Avoid repeated grids, stripes, boxes, arbitrary labels, and piles of generic props. The palette and lighting must fit the supplied place and time: use clear daylight for day, soft directional light at dawn, motivated practical lights at night, and preserve shadow detail in every case. Do not default every location to navy night.
Scene name: "${name}". It shows: ${description}. Draw exactly this place and era; do not reuse the Eiffel Tower, a 1925 calendar or the Paris hotel room unless the description says so.
${aspect === "portrait" ? 'PORTRAIT STAGING: draw the full 1920x1080 environment but compose the main subject in the central world strip x=656-1264. The final camera outputs 1080x1920. Use foreground depth, vertical architecture and a focused hero prop. Place key mechanisms near x=960, y=540. Background supports and scenery may extend beyond the strip.' : ''}
${feedback ? `VISUAL REVIEW FEEDBACK TO APPLY: ${feedback}` : ""}
${retryError ? `PREVIOUS ATTEMPT WAS REJECTED BY THE LOCAL SAFETY CHECK: ${retryError}\nRegenerate the complete scene from scratch. Do not repeat the rejected construct. The code must contain no import statement, no call to __import__, and no identifier or attribute containing double underscores. Use only the supplied drawing helpers and Python built-ins needed for drawing.` : ""}
Signature: def draw_${name}(c, t, gt, sc, kit, skia, spec):  # c = skia Canvas, t = global seconds, gt = seconds since shot start
MOVING PROPS: for each named prop_motion object requested in the description, draw its stationary supports first. Call kit.begin_prop(c, spec, "exact_track_name", gt, pivot_x, pivot_y), draw only that moving part in world coordinates, then c.restore(). The helper saves the canvas even when a track is absent. Keep every save/restore balanced. Rotation uses degrees. For falling balls use translation, for a lever or pendulum use a pivot at its hinge. Use separate named tracks for parts with different timings.
Start with pal = spec["pal"]. It has RGB tuples sky, wall, ground, accent, dark, light and a mood. Use it as the base, with restrained variations for material, light and contrast. Keep the architecture recognizable across coverage; use v = spec.get("variant", 0) only for subtle foreground parallax or a small change in environmental motion, never to replace the location. Use architectural details, working props and period materials that belong to this exact place. Ban floating stars, rings, confetti, abstract dots and arbitrary decorative shapes. Stars belong only in a visible night sky.
LAYERS, in this order: 1) sky or back wall as a gradient 2) distant skyline, landscape, shelves or window view in lower contrast 3) mid-ground architecture and furniture 4) floor or ground with a clear horizon 5) a few foreground silhouettes at the edges 6) any story-required physical sign 7) light and shadow. Build depth with overlapping shapes and perspective; do not fill space for its own sake. Choose one focal landmark or object that identifies this exact location. Use gt to animate one small motivated environmental detail (for example a turning fan, drifting steam, moving reflection, swaying branch, or passing light) without making the background compete with the character.
SAFE AREA: characters are drawn later by the tool in the middle band x 380-1540, y 420-1040. Keep that band calm (floor, low furniture, background wall); put the busy props at the left and right edges (x below 400 and above 1520) and high up (y below 420).
TEXT (very important): do not add decorative labels. Use at most ONE physical sign, and only if the location description explicitly calls for it; never invent labels such as "SAFETY", dock numbers, department names, dates or slogans. Use kit.sign(c, "TEXT", cx, cy, size, fill, text_colour, pal["dark"]) for that one sign; never put it in the safe area. Text of 1 to 3 words, upper case, ASCII, size 44 to 80; never draw anything over it. Never call kit.label directly. Never rotate or skew text (skew stays 0).
DRAWING HELPERS (all take the canvas first; colours are (r,g,b) tuples of ints 0-255; NEVER write a colour as a hex string and never use the hash character anywhere in the code, comments included, the chat page corrupts it; w = outline width, default 6; v = outline colour, pass pal["dark"]):
kit.rect(c,x0,y0,x1,y1,fill,w=6,r=0,v=OUT)  r>0 rounds the corners;  kit.circ(c,x,y,r,fill,w=6,v=OUT);  kit.oval(c,x0,y0,x1,y1,fill,w=6,v=OUT) (also accepts rect-style w,r,v);  kit.poly(c,[(x,y),...],fill,w=6,v=OUT);  kit.line(c,x0,y0,x1,y1,w=6,v=OUT);  kit.shape(c,skia_path,fill,w=6,v=OUT)
kit.sky_grad(c,top,bottom,y1=760)  gradient from the top of the frame down to y1;  kit.floor_boards(c,y0,y1,fill,dark)  floor or ground plate;  kit.mix(a,b,k)  blend two colours;  kit.shadow(c,x0,y0,x1,y1,a=70)  soft ground shadow (draw under each standing prop);  kit.shade(c,x0,y0,x1,y1,a=45)  dark overlay for the shaded side of a prop
kit.building(c,x0,y0,x1,y1,fill,dark,glass,cols=4,rows=5,seed=1)  building with roof ledge, window grid, door and shadow;  kit.window_grid(c,x0,y0,x1,y1,cols,rows,glass,dark,seed=1);  kit.crate(c,x,y,s,fill,dark)  y is the bottom edge;  kit.barrel(c,x,y,w,h,fill,dark)  x is the centre, y the bottom;  kit.lamp_post(c,x,y,h,dark)  y is the bottom;  kit.tree(c,x,y,h,leaf,dark)  y is the bottom
kit.add_light(c,x,y,r,color,alpha)  small additive glow centred on a visible practical light; keep alpha restrained and align it to the drawn bulb
kit.cloud(c,x,y,scale,fill=(255,255,255))  a puffy cloud (white by default; tint it toward pal["light"] at sunset or dark grey for storms), use 2 or 3 at different scales and let one drift with gt (x + gt * 6). Use gt for one more small moving detail (swaying sign, steam, a bird).
LIGHTING: make each source visible and put the light where it would physically land. If pal["mood"] == "night", finish with kit.night(c, [("pool",x,y,r,alpha), ("oval",x,y,rx,ry,alpha)], ambient=(74,90,154)) using restrained, localized pools for visible lamps or windows; add a small warm glow at the actual bulbs. In daytime do not darken the picture; use a directional patch from a visible window or sun and let it fall across a wall, floor, or prop. Use dawn light only when the scene calls for it. Keep the central character area readable, retain detail in shadows, and avoid oversized blank light blobs.
STRUCTURE EXAMPLE (helper-call shape only; do not copy its generic architecture or colors into the requested location):
@0 def draw_example(c, t, gt, sc, kit, skia, spec):
@1 pal = spec["pal"]; v = spec.get("variant", 0); D = pal["dark"]
@1 kit.sky_grad(c, pal["sky"], kit.mix(pal["sky"], pal["light"], 0.6), 640)
@1 kit.building(c, 80, 220, 440, 640, pal["wall"], D, pal["sky"], 3, 4, seed=v)
@1 kit.floor_boards(c, 640, 1100, pal["ground"], D)
@1 kit.lamp_post(c, 1510, 700, 300, D)
@1 if pal["mood"] == "night":
@2 kit.night(c, [("pool", 1510, 420, 250, 0.55)], ambient=(74, 90, 154))
@2 kit.add_light(c, 1510, 405, 42, pal["accent"], 0.2)
@0 SCENES = {"example": draw_example}
Rules: only draw (no imports, no files, no network, no os/sys, no double-underscore names, no exec/eval/open). Do not define helper functions other than the one scene function.
Chat pages destroy leading spaces, so DO NOT indent with spaces or tabs: start every line with @N and one space, where N is the indent level (0 for no indent), exactly like the example. Every non-empty code line begins with @N. Keep the code in plain ASCII. Finish outside the function with this exact module-level line: @0 SCENES = {"${name}": draw_${name}}
Reply with ONLY the code between two marker lines, exactly like:
#BEGIN
<code>
#END`;
}
