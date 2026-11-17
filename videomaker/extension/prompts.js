// Prompt templates sent to the selected web assistant. Each demands machine-readable output that app.js validates.
export const TARGET = {
  short: { words: 300, range: "250-340", min: 200, max: 380, label: "about 2 minutes" },
  long: { words: 1350, range: "1200-1500", min: 1050, max: 1650, label: "8 to 10 minutes" },
};

const STYLE = `The channel makes 2D ink-line animated "money stories on paper": true, well-documented stories about scams, business blunders, financial history and clever tricks, told with dry humour and a twist. Narration is English only.`;
const VISUAL_STYLE = `VISUAL DIRECTION: original round-headed puppet characters with compact bodies and thick, consistent near-black outlines; hard-edged shadow across the lower face; moody deep-navy night scenes with warm practical lights, glowing windows and soft bloom; dense layered location props; expressive poses that snap with a small overshoot; mouth shapes held for a few frames; deliberate push-ins, pans and brisk cuts; use newspapers, papers, money, maps and stamps as story-driven inserts. Keep this look consistent across all shots while inventing original characters and artwork. Do not reproduce another creator's characters, designs or exact frames.`;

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

export function project(fmt, scriptText, title, errors = null) {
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
  {"kind":"scene","set":"office|sky|flat", "chars":["<speaker>",...], "tag":"place and year (optional)", "name":"lower-third name (optional)", "sub":"lower-third subtitle (optional)", "pop":"short punchy text (optional)", "stamp":"SOLD (optional)", "push":0.07, "cam":"establish|portrait|follow|snap|dolly|stamp|reveal|tension|closeup (optional)", "fx":["flash","shake"] (optional), "ending":"polaroid" (last scene shot only), "payoff":"4 to 8 word handwritten punchline (with ending)",
   "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"map","route":["Paris","Vienna","Rome"], "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"insert","prop":"newspaper|document|cash|tag","headline":"3 to 7 words printed on the prop","chars":[], "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"card","lines":[{"who":"narrator","text":"chapter title or punchline"}]}
 ],
 "needs_scenes": [{"name":"<new set name>","description":"what the background shows"}]   // only if you use a set other than office/sky/flat
}
RULES:
- CAST AND VOICE: give each speaking character a "voice_profile" of "female" or "male" in cast. Use heart, sarah, or emma for female characters, including LADY. Keep each character's voice consistent across all shots.
- STORYBOARD: stage the action as a sequence of visible decisions and consequences. Establish geography when entering a location, use a reaction or a prop close-up for the turning point, then show what changed. Keep screen positions consistent within dialogue and frame the current speaker on the important line.
- ON-SCREEN TEXT: show a short place/year tag on first arrival and a lower-third only on a character's first introduction. Use one primary text element per beat. Reserve pops and stamps for consequential numbers or outcomes; avoid repeating whole narration lines. Props should carry text when it belongs on the object.
- Shots of 1-3 lines, each line one sentence of at most 25 words. Keep the narration's wording; do not drop or add sentences.
- Open with a scene shot (use a tag). Every "[CHAPTER: Title]" marker in the narration becomes a "card" shot (black card with white text) with that title (marker text is not spoken twice; the card line is the title). Also end with a card for the last teaser line.
- Keep every NAME: exchange in the same set with the same two characters in "chars" and stable screen positions. Establish the pair, then alternate speaker close-ups and listener reactions as the conversation turns. An insert may show an object they handle without moving the encounter. Change locations only when the story moves.
- CAMERA (you are the director; choose per shot from what the sentence DOES, never the same "cam" three shots in a row): "establish" = first shot of the video or a new place (starts zoomed in, pulls out); "portrait" = one character thinking, confessing or lying (slow push in on the face); "follow" = a two-person dialogue (camera glides to whoever speaks); "snap" = a sudden fact or number (quick punch-in); "reveal" = a surprise, start tight on a detail and pull back; "tension" = danger, a risk building, a deadline (slow push in); "stamp" = a verdict or stamp word (zoom, shake, flash); "closeup" = a big face-and-emotion beat (shock, a lie, a confession): the set blurs and the speaker fills the frame; "dolly" = calm narration. Use closeup about once in 6 shots, only with a character, never twice in a row. "fx": ["flash"] on the twist or a big reveal, ["shake"] on an impact, crash or slam; use fx on at most 1 shot in 5. Leave "cam" out if unsure.
- MAPS: when the story travels (a journey, a trade route, money moving between places) use a "map" kind shot with "route" = 2 to 4 real place names (ASCII, at most 18 chars each); a dotted route draws between them. Needs no set, no chars; at most 2 per video, never first, never two in a row.
- INSERTS: about one shot in six (at least 2 in a long video) is a close-up "insert" kind shot of a prop the sentence is about: a newspaper headline, a document, cash, a price tag. Give it "prop" and a short "headline" (the key fact or number, ASCII, at most 7 words); a red marker circles it. Inserts need no set, no chars; never two in a row; never the first shot.
- POLAROID ENDING: on the LAST scene shot before the final card set "ending":"polaroid" and "payoff" (a wry 4-8 word line). The camera flashes, freezes into a tilted polaroid, a red marker circles the first character in "chars" (put the main character first) and the payoff is handwritten under it. Use it once per video.
- For a "pop" or "stamp", set "emphasis_line" to the 1-based index of the matching spoken line in that shot and "emphasis_fraction" to where the key word lands within it (0 at the start, 1 at the end). Use one emphasis per shot. Leave a pause for the viewer to read it.
- LOCATIONS (important): the built-in sets are NOT generic. "office" is a 1920s Paris hotel room with a calendar reading 1925 and the Eiffel Tower in the window. "sky" is the Eiffel Tower at night over Paris. Use office or sky ONLY if this story really happens in Paris around 1925. For every other story invent a set name for each real location and era (for example farm_1869, courtroom, harbor, bank_lobby, street_market), list each in "needs_scenes" with a one-sentence description that states the place, the year and what is visible, and use those names in "set". Plan distinct sets around real story beats (typically 4 to 6 for a short and 6 to 10 for a long). Stay in each set as long as needed and return when the action does. Do NOT use "flat". Put any word, stamp or number on top of a real location set.
- MANDATORY SCENE COUNT: A short project must use at least 4 distinct custom scene set names; a long project must use at least 6. A different custom set means a different background function and one entry in needs_scenes. The validator rejects projects below these minimums. Do not repeat one background name for separate locations in the story.
- Reply with ONLY the JSON object, no code fence, no commentary.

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

export function scene(name, description, feedback = "", retryError = "") {
  return `Write one Python background-drawing function for a skia-python animation tool, 1920x1080. This must look like a polished hand-inked 2D cartoon background, not a diagram: a uniform near-black outline of about 6 px on EVERY shape, rich layered depth, many varied props, soft shadows, one clear light mood. Quality matters more than brevity; take the lines you need (80 to 160 lines is normal). ORIGINAL art only: do not imitate any existing film, game, brand or channel.
Scene name: "${name}". It shows: ${description}. Draw exactly this place and era; do not reuse the Eiffel Tower, a 1925 calendar or the Paris hotel room unless the description says so.
${feedback ? `VISUAL REVIEW FEEDBACK TO APPLY: ${feedback}` : ""}
${retryError ? `PREVIOUS ATTEMPT WAS REJECTED BY THE LOCAL SAFETY CHECK: ${retryError}\nRegenerate the complete scene from scratch. Do not repeat the rejected construct. The code must contain no import statement, no call to __import__, and no identifier or attribute containing double underscores. Use only the supplied drawing helpers and Python built-ins needed for drawing.` : ""}
Signature: def draw_${name}(c, t, gt, sc, kit, skia, spec):  # c = skia Canvas, t = global seconds, gt = seconds since shot start
Start with pal = spec["pal"]. It has RGB tuples sky, wall, ground, accent, dark, light and a text mood. Keep the room layout, light direction and key props fixed across coverage. Use architectural details, working props and period materials that belong to this exact place. Ban floating stars, rings, confetti, abstract dots and arbitrary decorative shapes. Stars belong only in a visible night sky.
LAYERS, in this order, all of them: 1) sky or back wall as a gradient (kit.sky_grad) 2) far background (skyline, hills, shelves, window view) in a lighter, less saturated tone 3) mid-ground buildings or furniture (kit.building, kit.tree, kit.lamp_post, kit.crate, kit.barrel, plus your own shapes) 4) the ground or floor (kit.floor_boards) with a darker band at the horizon 5) foreground props at both edges (a stack of crates, a plant, a lamp, a bench, a cart) 6) text signs last 7) lighting last. Build depth with overlapping layers and a few recognizable period props. Use a clear focal point and one plausible motivated light source. Add texture and small details where the materials and action call for them.
SAFE AREA: characters are drawn later by the tool in the middle band x 380-1540, y 420-1040. Keep that band calm (floor, low furniture, background wall); put the busy props at the left and right edges (x below 400 and above 1520) and high up (y below 420).
TEXT (very important, the most common mistake): every word must sit on a plaque. Use kit.sign(c, "TEXT", cx, cy, size, fill, text_colour, pal["dark"]) which sizes the plaque to the text and centres it at (cx, cy); it returns the box (x0,y0,x1,y1). Rules: at most 3 signs in the whole scene; text of 1 to 3 words, upper case, ASCII, size 44 to 80; the text colour must contrast strongly with the plaque (light text on dark plaque or the reverse); never place two signs closer than 140 px; never put a sign inside the safe area; never draw anything over a sign after it. Never call kit.label directly except inside a sign. Never rotate or skew text (skew stays 0).
DRAWING HELPERS (all take the canvas first; colours are (r,g,b) tuples of ints 0-255; NEVER write a colour as a hex string and never use the hash character anywhere in the code, comments included, the chat page corrupts it; w = outline width, default 6; v = outline colour, pass pal["dark"]):
kit.rect(c,x0,y0,x1,y1,fill,w=6,r=0,v=OUT)  r>0 rounds the corners;  kit.circ(c,x,y,r,fill,w=6,v=OUT);  kit.oval(c,x0,y0,x1,y1,fill,w=6,v=OUT);  kit.poly(c,[(x,y),...],fill,w=6,v=OUT);  kit.line(c,x0,y0,x1,y1,w=6,v=OUT);  kit.shape(c,skia_path,fill,w=6,v=OUT)
kit.sky_grad(c,top,bottom,y1=760)  gradient from the top of the frame down to y1;  kit.floor_boards(c,y0,y1,fill,dark)  floor or ground plate;  kit.mix(a,b,k)  blend two colours;  kit.shadow(c,x0,y0,x1,y1,a=70)  soft ground shadow (draw under each standing prop);  kit.shade(c,x0,y0,x1,y1,a=45)  dark overlay for the shaded side of a prop
kit.building(c,x0,y0,x1,y1,fill,dark,glass,cols=4,rows=5,seed=1)  building with roof ledge, window grid, door and shadow;  kit.window_grid(c,x0,y0,x1,y1,cols,rows,glass,dark,seed=1);  kit.crate(c,x,y,s,fill,dark)  y is the bottom edge;  kit.barrel(c,x,y,w,h,fill,dark)  x is the centre, y the bottom;  kit.lamp_post(c,x,y,h,dark)  y is the bottom;  kit.tree(c,x,y,h,leaf,dark)  y is the bottom
kit.cloud(c,x,y,scale,fill=(255,255,255))  a puffy cloud (white by default; tint it toward pal["light"] at sunset or dark grey for storms), use 2 or 3 at different scales and let one drift with gt (x + gt * 6). Use gt for one more small moving detail (swaying sign, steam, a bird).
LIGHTING: if pal["mood"] == "night", finish with  kit.night(c, [("pool",x,y,r,alpha), ("oval",x,y,rx,ry,alpha)], ambient=(74,90,154))  with one light per lamp or lit window and glow circles at each lamp. In daytime add a warm light patch (a big translucent oval of pal["light"] on the floor) and do not darken the picture.
EXAMPLE of the expected richness and structure (a different place, a harbour; match this level of detail, not the content):
@0 def draw_example(c, t, gt, sc, kit, skia, spec):
@1 pal = spec["pal"]; v = spec.get("variant", 0); D = pal["dark"]
@1 kit.sky_grad(c, pal["sky"], kit.mix(pal["sky"], pal["light"], 0.6), 640)
@1 kit.cloud(c, 300 + gt * 6, 170, 1.4); kit.cloud(c, 1400 + gt * 4, 120, 1.0)
@1 for i in range(6):
@2 h = 150 + (i * 53 + v * 40) % 130
@2 kit.rect(c, i * 330 - 40, 640 - h, i * 330 + 230, 640, kit.mix(pal["wall"], pal["sky"], 0.5), 5, 0, D)
@1 kit.floor_boards(c, 640, 1100, pal["ground"], D)
@1 kit.building(c, 40, 200, 380, 650, pal["wall"], D, pal["sky"], 3, 4, seed=v)
@1 kit.crate(c, 1560, 1000, 150, pal["accent"], D); kit.crate(c, 1700, 1000, 120, pal["wall"], D); kit.barrel(c, 1840, 1010, 90, 130, pal["accent"], D)
@1 kit.lamp_post(c, 1500, 700, 330, D)
@1 kit.sign(c, "HARBOR", 215, 120, 62, pal["light"], D, D, post=0)
@1 if pal["mood"] == "night":
@2 kit.night(c, [("pool", 1500, 380, 320, 0.8)], ambient=(74, 90, 154))
@0 SCENES = {"example": draw_example}
Rules: only draw (no imports, no files, no network, no os/sys, no double-underscore names, no exec/eval/open). Do not define helper functions other than the one scene function.
Chat pages destroy leading spaces, so DO NOT indent with spaces or tabs: start every line with @N and one space, where N is the indent level (0 for no indent), exactly like the example. Every non-empty code line begins with @N. Keep the code in plain ASCII. Finish outside the function with this exact module-level line: @0 SCENES = {"${name}": draw_${name}}
Reply with ONLY the code between two marker lines, exactly like:
#BEGIN
<code>
#END`;
}
