// Prompt templates sent to the assistant (Claude). Each demands machine-readable output that app.js validates.
export const TARGET = {
  short: { words: 300, range: "250-340", label: "about 2 minutes" },
  long: { words: 1350, range: "1200-1500", label: "8 to 10 minutes" },
};

const STYLE = `The channel makes 2D ink-line animated "money stories on paper": true, well-documented stories about scams, business blunders, financial history and clever tricks, told with dry humour and a twist. Narration is English only.`;

export function topics(fmt, avoid = []) {
  return `${STYLE}
Suggest 5 different topics for a ${TARGET[fmt].label} video. Each must be a TRUE story that can be told with 2-3 simple cartoon characters.
${avoid.length ? "Do not repeat these: " + avoid.join("; ") + "\n" : ""}Reply with ONLY one JSON object, no code fence, no commentary:
{"topics":[{"title":"...","hook":"one sentence that makes people curious","era":"place and year","fact_checks":["specific claims the creator must verify before publishing"]}]}`;
}

export function script(fmt, topic) {
  const t = TARGET[fmt];
  const chapters = fmt === "short" ? "2 or 3 short chapters" : "5 to 7 chapters";
  const skits = fmt === "short" ? "at least 2" : "one about every 30 seconds of video (roughly every 75 spoken words)";
  return `${STYLE}
Write the narration for a ${t.label} video (${t.range} words, about ${t.words}; the voice speaks about 150 words per minute) on this topic: "${topic}".
Follow this recipe exactly:
1. SENTENCES: short, spoken, average about 7 words (mix of 3-word punches and a few longer ones, never over 15). Natural spoken English like a friend telling a story. Do not shorten the story just to be brief: use the full word range.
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

export function project(fmt, scriptText, title, errors = null) {
  return `Convert this narration into a JSON project for an animation tool.
${errors ? "Your previous JSON failed validation. Fix ALL of these and return the full corrected JSON:\n- " + errors.join("\n- ") + "\n\n" : ""}Title: ${title}
Format: ${fmt} (${TARGET[fmt].range} spoken words in total; keep the script's wording).

SCHEMA (all text English, ASCII punctuation only):
{
 "title": "...",
 "narrator": "narrator",
 "voices": {"narrator":"narrator", "<speaker>":"george|puck|fenrir|lewis|fable"},
 "cast": {"<speaker>": {"look":"LUSTIG" or "BUYER", "x": 400-1500, "face": -0.7..0.7, "hat": true|false}},
 "shots": [
  {"kind":"scene","set":"office|sky|flat", "chars":["<speaker>",...], "tag":"place and year (optional)", "name":"lower-third name (optional)", "sub":"lower-third subtitle (optional)", "pop":"short punchy text (optional)", "stamp":"SOLD (optional)", "push":0.07,
   "lines":[{"who":"narrator","text":"one sentence"}]},
  {"kind":"card","lines":[{"who":"narrator","text":"chapter title or punchline"}]}
 ],
 "needs_scenes": [{"name":"<new set name>","description":"what the background shows"}]   // only if you use a set other than office/sky/flat
}
RULES:
- Shots of 1-3 lines, each line one sentence of at most 25 words. Keep the narration's wording; do not drop or add sentences.
- Open with a scene shot (use a tag). Every "[CHAPTER: Title]" marker in the narration becomes a black "card" shot with that title (marker text is not spoken twice; the card line is the title). Also end with a card for the last teaser line.
- Each NAME: dialogue skit becomes consecutive scene shots with exactly those two characters in "chars", alternating speakers; narrator shots go between skits.
- Vary "set", "push" and "pop" so consecutive shots do not look identical.
- Every speaker in "chars" must exist in "cast" and have a voice. Narrator-only shots may have "chars": [].
- LOCATIONS (important): the built-in sets are NOT generic. "office" is a 1920s Paris hotel room with a calendar reading 1925 and the Eiffel Tower in the window. "sky" is the Eiffel Tower at night over Paris. "flat" is an empty dark-blue background. Use office or sky ONLY if this story really happens in Paris around 1925. For every other story, do NOT use them: invent a set name for each real location and era in the story (for example farm_1869, courtroom, harbor, bank_lobby, street_market), list each in "needs_scenes" with a one-sentence description that states the place, the year and what is visible (buildings, props, light, weather), and use those names in "set". Use 3 to 6 new sets per video and reuse them across shots. Do not put a calendar or landmark in a description unless it belongs to the story. Use "flat" only for abstract moments (money, numbers).
- Reply with ONLY the JSON object, no code fence, no commentary.

NARRATION:
${scriptText}`;
}

export function scene(name, description) {
  return `Write one Python background-drawing function for a skia-python (skia-python 144) animation tool, 1920x1080, thick black ink-line style on paper-coloured or muted flat colours, mood to match the story.
Scene name: "${name}". It shows: ${description}. Draw exactly this place and era; do not reuse the Eiffel Tower, a 1925 calendar or the Paris hotel room unless the description says so.
Signature: def draw_${name}(c, t, gt, sc, kit, skia, spec):  # c = skia Canvas, t = global seconds, gt = seconds since shot start
Helpers you may use: sc.sky(c), sc.stars(c,t), sc.moon(c,x,y,r), sc.cloud(c,x,y,scale), sc.far_city(c,x,n), sc.paris_block(...), sc.office_bg(c,t,gt), kit.fp(color_or_rgb) returns a filled skia.Paint, kit.K, skia.Rect, skia.Path, c.drawRect/drawCircle/drawPath, c.save()/translate()/restore().
Rules: only draw (no imports, no files, no network, no os/sys, no double-underscore names, no exec/eval/open). Keep it fast (under 60 draw calls). Characters are drawn by the tool on top.
Chat pages destroy leading spaces, so DO NOT indent with spaces or tabs: start every line with @N and one space, where N is the indent level (0 for no indent), e.g. the line def f(c): is written "@0 def f(c):", its body "@1 x = 1", a nested body "@2 y = 2". Every non-empty code line begins with @N. Keep the code in plain ASCII. Finish with: SCENES = {"${name}": draw_${name}}
Reply with ONLY the code between two marker lines, exactly like:
#BEGIN
<code>
#END`;
}
