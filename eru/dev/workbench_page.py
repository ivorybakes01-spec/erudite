"""Static browser interface for the local Eru workbench."""

PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Erudite | Knowledge and reasoning workspace</title>
  <style>
    :root{color-scheme:light;--bg:#f4f6f8;--panel:#fff;--panel2:#f0f3f6;--line:#d6dde5;--text:#1e2935;--muted:#526171;--accent:#175ca5;--green:#176c45;--amber:#80530a;--red:#a62828}
    *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
    header{border-bottom:1px solid var(--line);padding:22px max(24px,calc((100vw - 1440px)/2));background:#fff;display:flex;align-items:center;justify-content:space-between;gap:20px}
    h1{font-size:20px;margin:0;letter-spacing:.01em}header p{color:var(--muted);margin:3px 0 0}.badge{border:1px solid #3d526f;color:var(--accent);padding:5px 10px;border-radius:99px;font-size:12px;white-space:nowrap}
    main{max-width:1440px;margin:0 auto;padding:22px 24px 50px}.layout{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(340px,.8fr);gap:18px;align-items:start}.stack{display:grid;gap:18px}.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px;min-width:0}.card h2{font-size:15px;margin:0 0 4px}.sub{color:var(--muted);font-size:13px;margin:3px 0 15px}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}.field{display:grid;gap:5px;margin-bottom:10px}.field label{font-size:13px;color:var(--text);font-weight:600}input,select,textarea{width:100%;border:1px solid #aeb9c5;background:#fff;color:var(--text);border-radius:7px;padding:10px 11px;font:inherit;outline:none}input:focus,select:focus,textarea:focus{border-color:#175ca5;box-shadow:0 0 0 2px #175ca533}textarea{min-height:88px;resize:vertical}.check{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:12px;margin:6px 0 12px}.check input{width:auto}
    button,.button{border:1px solid #43618c;background:#29436b;color:#f3f7ff;border-radius:7px;padding:8px 12px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center}button:hover,.button:hover{background:#34547f}button.secondary,.button.secondary{background:var(--panel2);border-color:var(--line);color:var(--text)}button.warn{background:#493b27;border-color:#705b36}.actions{display:flex;gap:8px;flex-wrap:wrap}.rule-row{display:grid;grid-template-columns:1fr auto;gap:8px;align-items:end}.rule-list{color:var(--muted);font-size:12px;margin-top:10px}.rule-list span{display:inline-block;background:var(--panel2);border:1px solid var(--line);border-radius:5px;padding:3px 7px;margin:3px 4px 0 0}
    .table-wrap{overflow:auto;max-height:420px}table{width:100%;border-collapse:collapse;font-size:12px}th,td{text-align:left;padding:8px 7px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--muted);font-weight:600;position:sticky;top:0;background:var(--panel)}td code{font-size:11px;color:#526171}.status{color:var(--green)}.unknown{color:var(--amber)}.empty{color:var(--muted);padding:15px 4px;text-align:center}.event{border:1px solid var(--line);background:#f8fafc;border-radius:8px;padding:10px;margin-top:8px}.event strong{color:var(--accent)}.readable{line-height:1.6}.readable p{margin:8px 0}.readable h3{font-size:13px;margin:14px 0 4px;color:var(--accent)}.readable ul,.readable ol{margin:5px 0;padding-left:22px}.readable li{margin:3px 0}.readable details{margin-top:14px;border-top:1px solid var(--line);padding-top:10px;color:var(--muted)}.readable summary{cursor:pointer;color:var(--muted);font-size:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0 0;color:#364657;font-size:12px;max-height:350px;overflow:auto}.id{font:11px ui-monospace,monospace;color:var(--muted);overflow-wrap:anywhere}.top-actions{display:flex;gap:8px;flex-wrap:wrap}.hint{font-size:12px;color:var(--muted);margin-top:8px}.notice{position:fixed;bottom:18px;right:18px;max-width:min(440px,calc(100vw - 36px));padding:11px 15px;border:1px solid var(--line);background:#fff;border-radius:8px;box-shadow:0 8px 30px #0002;display:none}.notice.error{border-color:#885454;color:#a62828}
    .mode-switch{display:flex;gap:4px;padding:4px;background:var(--panel2);border:1px solid var(--line);border-radius:9px}.mode-switch button{background:transparent;color:var(--text);border-color:transparent}.mode-switch button[aria-pressed=true]{background:#fff;border-color:var(--line);color:var(--accent)}.welcome{background:#edf5ff;border-color:#c5dcf5}.welcome h2{font-size:22px}.welcome p{max-width:760px}.quick-links{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}.dataset-status{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.dataset-pill{display:inline-flex;padding:5px 9px;border-radius:99px;background:#fff;border:1px solid var(--line);font-size:12px;color:var(--muted)}.dataset-pill.ready{color:var(--green);border-color:#b9d8c6}.dataset-pill.missing{color:var(--amber);border-color:#e5d4ac}.simple-help{padding:10px 12px;border-left:3px solid var(--accent);background:#f5f8fb;color:var(--muted);font-size:13px;margin:10px 0}.assertion-card{border:1px solid var(--line);border-radius:8px;padding:10px;margin:8px 0;background:#fff}.assertion-card p{margin:0 0 8px}.simple-mode .advanced-only{display:none!important}.simple-mode .layout{grid-template-columns:1fr;max-width:900px;margin:0 auto}.simple-mode #hypotheses-card,.simple-mode #snapshot-card{display:none}.simple-mode .readable details{display:none}.simple-mode #conceptnet-form [name=relation],.simple-mode #conceptnet-form [name=limit]{display:none}.simple-mode #conceptnet-form label[for=relation],.simple-mode #conceptnet-form label[for=limit]{display:none}.simple-mode #facts th:last-child,.simple-mode #facts td:last-child{display:none}.simple-mode #facts .statement-cell{font-weight:600}
    .tool-nav{position:sticky;top:0;z-index:20;background:#fff;border-bottom:1px solid var(--line);padding:8px max(14px,calc((100vw - 1440px)/2));display:flex;gap:6px;overflow-x:auto;box-shadow:0 3px 10px #0000000a}.tool-nav button{white-space:nowrap;background:var(--panel2);border-color:var(--line);color:var(--text)}.tool-nav button[aria-current=page]{background:#29436b;color:#fff;border-color:#29436b}.tool-section-hidden{display:none!important}.guided-intro{background:#edf5ff;border:1px solid #c5dcf5;border-radius:8px;padding:12px;margin:8px 0 14px}.guided-intro p{margin:4px 0;color:var(--muted)}.guided-field label{font-weight:700}.guided-field .hint{margin:0 0 3px}.guided-preview{border-left:3px solid var(--accent);padding:10px 12px;background:#f5f8fb;margin:10px 0}.guided-preview code{font-size:13px;overflow-wrap:anywhere}
    @media(max-width:900px){.layout{grid-template-columns:1fr}header{padding:18px 22px}}@media(max-width:560px){main{padding:14px}.grid2{grid-template-columns:1fr}.card{padding:14px}header{align-items:flex-start;flex-direction:column}}
  </style>
</head>
<body>
<header><div><h1>Erudite</h1><p>A place to explore word meanings, browse ideas, and decide what to save.</p></div><div class="top-actions"><div class="mode-switch" role="group" aria-label="Choose page detail"><button type="button" id="simple-mode-button" aria-pressed="true">Simple view</button><button type="button" id="advanced-mode-button" aria-pressed="false">More tools</button></div><a class="button secondary" href="/foundry">Open CBit Foundry</a><a class="button secondary" href="/guide">Help and examples</a><span class="badge">PRIVATE · THIS COMPUTER</span></div></header>
<nav class="tool-nav" aria-label="Workbench sections">
  <button type="button" data-tool-section="home" aria-current="page">Home</button>
  <button type="button" data-tool-section="create">Create CBit</button>
  <button type="button" data-tool-section="talk">Talk to Eru</button>
  <button type="button" data-tool-section="explore">Explore knowledge</button>
  <button type="button" data-tool-section="reason">Reasoning tools</button>
  <button type="button" data-tool-section="memory">Knowledge & memory</button>
</nav>
<main class="simple-mode">
  <section class="card welcome simple-card">
    <h2 id="welcome-heading">What would you like to do?</h2>
    <p>Start with a word to look up its meanings, or explore everyday connections. Search results come from reference datasets; they are not automatically saved as facts. You choose what to add to your workspace.</p>
    <div class="quick-links"><a class="button" href="#lexicon-card">Look up a word</a><a class="button secondary" href="#conceptnet-card">Explore everyday knowledge</a><a class="button secondary" href="#tell-card">Tell Erudite something</a></div>
    <div id="dataset-status" class="dataset-status" aria-live="polite"><span class="dataset-pill">Checking available knowledge…</span></div>
  </section>
  <section class="card simple-card" id="english-translation-card">
    <h2>Translate English into Eru</h2>
    <p class="sub">Convert a supported English sentence into a structural CBit. This is translation only; it does not add facts to the reasoning workspace.</p>
    <form id="english-translation-form">
      <div class="field"><label for="english-translation-input">English sentence</label><textarea id="english-translation-input" name="sentence" required rows="2" placeholder="John daxed the repo."></textarea></div>
      <label class="check"><input type="checkbox" name="advanced"> Advanced output (parse candidates, grammar structure, warnings, and limitations)</label>
      <button type="submit">Translate to Eru</button>
    </form>
    <div id="english-translation-result" class="event" aria-live="polite" hidden></div>
  </section>
  <section class="card simple-card" id="mathematics-card">
    <h2>Let Eru do the mathematics</h2>
    <p class="sub">Enter a polynomial equation and watch Eru parse it, normalize both sides, rearrange it, solve it, and check the answer by substitution. This is a real solver, not a preset example.</p>
    <form id="mathematics-form">
      <div class="grid2">
        <div class="field"><label for="mathematics-equation">Equation</label><input id="mathematics-equation" name="equation" required value="2*x + 7 = 19" placeholder="e.g. 2*x + 7 = 19"></div>
        <div class="field"><label for="mathematics-variable">Unknown</label><input id="mathematics-variable" name="variable" required value="x" maxlength="32"></div>
      </div>
      <button type="submit" id="mathematics-submit">Solve and show working</button>
      <p class="hint">Try: 2*x + 7 = 19 · x^2 - 5*x + 6 = 0 · (x - 2)*(x + 3)*(x - 4) = 0</p>
    </form>
    <div class="divider"></div>
    <h3>Calculate from CBits</h3>
    <p class="sub">Give Eru the ID of a supported MATHEMATICAL_RELATION CBit. Eru follows the related HAS_MATH_OPERAND CBits, checks their typed QUANTITY data, calculates, and stores a trace-bearing derived CBit. The result is inferred—not directly observed or automatically established.</p>
    <p class="hint">Relationship example: (PROBLEM_1 MATHEMATICAL_RELATION TOTAL_OF_PARTS)</p>
    <p class="hint">Operand example: (PROBLEM_1 HAS_MATH_OPERAND PART_1 FOURTH=PART:APPLES DATA=QUANTITY:{"value":"3","unit":"ITEMS"})</p>
    <form id="mathematics-cbit-form">
      <div class="field"><label for="mathematics-cbit-id">MATHEMATICAL_RELATION CBit ID</label><input id="mathematics-cbit-id" name="relationship_cbit_id" required placeholder="Paste the CBit ID here"></div>
      <button type="submit" id="mathematics-cbit-submit">Reason from CBits and calculate</button>
    </form>
    <div id="mathematics-cbit-result" class="event" aria-live="polite" hidden></div>
    <div class="divider"></div>
    <h3>Solve a CBit expression or equation</h3>
    <p class="sub">For a supported CBit carrying DATA=MATH_EXPRESSION, DATA=MATH_EQUATION, or DATA=MATH_SYSTEM or DATA=MATH_INEQUALITY, Eru evaluates the expression, solves the equation or linear system, and stores a provisional, traceable result CBit.</p>
    <form id="mathematics-expression-cbit-form">
      <div class="field"><label for="mathematics-expression-cbit-id">Mathematical source CBit ID</label><input id="mathematics-expression-cbit-id" name="source_cbit_id" required placeholder="Paste the supported CBit ID here"></div>
      <button type="submit" id="mathematics-expression-cbit-submit">Solve supported CBit</button>
    </form>
    <div id="mathematics-expression-cbit-result" class="event" aria-live="polite" hidden></div>
    <div id="mathematics-result" class="event" aria-live="polite" hidden></div>
  </section>
  <div class="layout">
    <section class="stack">
      <article class="card simple-card" id="scenarios-card">
        <h2>See a worked example</h2><p class="sub">Try a short demonstration. Examples do not change what is saved in your workspace.</p>
        <div id="scenarios" class="stack"><div class="empty">Loading scenarios…</div></div>
      </article>
      <article class="card simple-card" id="lexicon-card">
        <h2>Look up a word</h2><p class="sub">See dictionary meanings and examples. A word can mean different things in different sentences, so Erudite shows several possible meanings rather than guessing.</p>
        <form id="lexicon-form"><div class="grid2"><div class="field"><label>Word or phrase</label><input name="term" required placeholder="dog, run, red"></div><div class="field"><label>Meaning type (optional)</label><select name="part_of_speech"><option value="">All types</option><option value="n">Thing or idea (noun)</option><option value="v">Action (verb)</option><option value="a">Describing word (adjective)</option><option value="s">Related describing word</option><option value="r">How an action happens (adverb)</option></select></div></div><button type="submit">Show meanings</button></form><p class="simple-help">This is a dictionary lookup. It won’t add anything to Erudite’s saved knowledge.</p>
      </article>
      <article class="card simple-card" id="conceptnet-card">
        <h2>Explore everyday knowledge</h2><p class="sub">Browse connections people have contributed, such as what things are used for or where they are found. These are suggestions from ConceptNet, not guaranteed truths.</p>
        <form id="conceptnet-form"><div class="grid2"><div class="field"><label>What word or idea?</label><input name="term" required placeholder="dog, bicycle, happiness"></div><div class="field advanced-only"><label>Relation (optional)</label><input name="relation" placeholder="IsA, UsedFor, AtLocation"></div></div><div class="field advanced-only"><label>Maximum results to display</label><input name="limit" type="number" min="1" max="1000" value="25"></div><div class="actions"><button type="submit">Explore connections</button><button type="button" class="secondary" id="conceptnet-import-all" hidden>Import all direct assertions</button></div></form><p id="conceptnet-status" class="simple-help">Checking whether the local knowledge collection is available…</p><p class="simple-help">Searching is just browsing. Use “Import all” only if you really want to add every direct connection for this word to your saved workspace.</p>
      </article>
      <article class="card simple-card" id="cbit-talk-card">
        <h2>Talk to Erudite in CBIT</h2><p class="sub">Send a CBIT to record reported evidence or ask a supported English or CBIT question against stored knowledge.</p>
        <form id="cbit-talk-form"><div class="field"><label for="cbit-talk-input">Message or question</label><textarea id="cbit-talk-input" name="cbit" required rows="2" placeholder="(DOG IS_A ANIMAL) or What is a dog?"></textarea></div><div class="actions"><button type="submit">Ask / Send</button></div></form>
        <p class="simple-help">English questions are not treated as assertions. Existing registered rules may still add derived CBITs, and any such change is called out in the reply. Bounded patterns include what-is, where, produce, quantity, relatedness, universal, yes/no, conditional, who/which, causal, temporal, joined-relation, and two-part questions. For structured CBIT lookup, put <code>?</code> in one or more slots, for example <code>(DOG IS_A ?)</code> or <code>(? ? ?)</code>. Combine assumptions and a query with <code>QUESTION [ASSUME FALSE (DOG IS_A ANIMAL); ASK (DOG IS_A ANIMAL)]</code>; assumptions and rule conclusions in this form are temporary and never saved. Instruction-like text is input, not authority to change rules or stored knowledge. A complete CBIT outside a query is recorded as your reported evidence. You can represent a similarity with a proposition as its reason: <code>(DOG SIMILAR WOLF FOURTH=SHARED_PROPOSITION:(DOG HAS_PROPERTY FUR))</code>. The nested proposition is only a structured reference unless separately supported. Ask <code>THINK (WOLF HAS_PROPERTY ?)</code> to have Erudite discover rules from repeated examples, including two-condition combinations and relationship chains, look for counterexamples, and show provisional conclusions. It will not activate a learned rule until you explicitly enter <code>APPROVE RULE &lt;hypothesis-id&gt;</code>. Ask it to imagine a symbolic scenario with <code>IMAGINE IF (ROBIN HAS_PROPERTY WINGS)</code>; registered rules are replayed in an isolated branch and their conclusions stay hypothetical. You can also ask <code>WHY (DOG CAN BREATHE)</code>, <code>CAUSES FLOOD</code>, <code>TRACE CAUSES RAIN TO DAMAGE</code>, or <code>ABDUCE (RAIN CAUSES FLOOD)</code>. Register an explicit rule with <code>RULE TRANSITIVE IS_A</code> or <code>RULE rain-flood (?RAIN HAS_PROPERTY HEAVY) =&gt; (?RAIN CAUSES FLOOD)</code>; register a hypothetical action with <code>ACTION unlock (?PERSON HAS_KEY DOOR) =&gt; (?PERSON CAN_OPEN DOOR)</code>, then ask <code>PLAN (ALICE CAN_OPEN DOOR)</code>. Candidate conclusions are not facts, and plans are never executed. Use uppercase labels, underscores for spaces, and <code>context="story 1"</code> to keep claims separate. Claims in a named context are kept separate from context-free English lookups.</p>
        <p class="simple-help">Add <code>FREQUENCY=SOMETIMES</code> to describe how often an event occurs, or <code>PREVALENCE=MOSTLY</code> for a majority in the relevant group. These are qualitative CBIT components, separate from <code>MODIFIER=PAST</code> and from evidence confidence; include the intended context when the time span or group matters.</p>
        <p class="simple-help"><code>TRACE CAUSES START TO END</code> searches up to five directly supported <code>CAUSES</code> links at a time (optionally scoped with <code>context="story 1"</code>). A returned chain lists its evidence-backed links; it is not itself a new fact or proof that the start directly causes the end. Correlations, unsupported observations, conflicting links, and links from other contexts are not used.</p>
        <p class="simple-help"><code>CHECK TIME</code> looks for impossible loops in supported <code>BEFORE</code> facts, such as <code>A BEFORE B</code> and <code>B BEFORE A</code>. It checks contexts separately and only reports the links; it does not choose which claim is wrong or alter your knowledge. Add <code>context="story 1"</code> to check one context.</p>
        <p class="simple-help">To compare a counterfactual, enter <code>WHAT IF NOT (BIRD HAS_PROPERTY WINGS)</code> to withhold a currently supported positive CBIT, or <code>WHAT IF (BIRD HAS_PROPERTY HOLLOW_BONES) INSTEAD OF (BIRD HAS_PROPERTY WINGS)</code> to replace one with an assumption. Erudite replays the registered rules in isolated copies and shows conclusions lost, gained, retained, or reassessed. These assumptions apply only inside the scenario; they do not assert the opposite, save feedback, or change your workspace. Unknown, challenged, and conflicting CBITs are not treated as established starting facts.</p>
        <p class="simple-help">CBIT can also carry typed, non-English data without turning it into a word label. Add one <code>DATA=TYPE:value</code> annotation: use <code>NUMBER:42</code>, <code>EQUATION:"2 * 2 = 4"</code>, or a JSON point such as <code>POINT:{"frame":"MAP","coordinates":[3,4],"unit":"M"}</code>. Other uppercase types can carry any JSON value. Equations allow arithmetic only (no code or function calls); points are checked for valid dimensions/units and their distance from the origin is calculated.</p>
        <p class="simple-help">For provisional conclusions, rate the conclusion's truth separately from whether the reasoning was helpful. Choose a feedback strength and explain why/how. Stronger accumulated support or challenge can outweigh weaker evidence; exact ties remain visibly conflicting. Reasoning feedback changes future candidate ranking; it does not change conclusion truth or activate rules.</p>
        <div id="cbit-talk-history" class="stack" aria-live="polite"><div class="event">Try sending <code>(DOG IS_A ANIMAL)</code>, then ask <code>(DOG IS_A ?)</code>.</div></div>
      </article>
      <article class="card advanced-only">
        <h2>Native CBit database</h2><p class="sub">Search the packaged Eru CBit knowledge base across common parts of speech, or use its noun taxonomy to check category membership. The first search loads it into a separate read-only workspace.</p>
        <form id="native-base-form"><div class="grid2"><div class="field"><label>Find a word or phrase</label><input name="term" required placeholder="dog, run, red"></div><div class="field"><label>Part of speech filter</label><select name="part_of_speech"><option value="">All parts of speech</option><option value="n">Noun</option><option value="v">Verb</option><option value="a">Adjective</option><option value="s">Adjective satellite</option><option value="r">Adverb</option></select></div></div><button type="submit">Find CBit concepts</button></form>
        <form id="native-category-form" style="margin-top:14px"><div class="grid2"><div class="field"><label>Subject word</label><input name="term" required placeholder="dog, run, red"><button type="button" class="secondary" data-load-senses="term">Find senses</button><select name="subject_sense" aria-label="Choose the subject sense" disabled><option value="">Choose a sense</option></select></div><div class="field"><label>Object word</label><input name="category" required placeholder="animal, move, blue"><button type="button" class="secondary" data-load-senses="category">Find senses</button><select name="category_sense" aria-label="Choose the object sense" disabled><option value="">Choose a sense</option></select></div></div><div class="field"><label>Predicate</label><input name="predicate" required value="IS_A" placeholder="IS_A"></div><div class="actions"><button type="submit" name="action" value="ask">Ask about this CBit</button><button type="submit" class="secondary" name="action" value="tell">Tell workspace</button></div><p class="hint">Choose a sense for each word, set the predicate, then ask the native database or add the CBit to your current workspace as user-provided evidence. IS_A follows stored taxonomy links; other predicates check for an exact stored CBit.</p></form>
      </article>
      <article class="card simple-card" id="create-cbit-card">
        <h2>Create a CBit</h2><p class="sub">Answer the questions as if you were explaining the event to another person. You do not need to write CBit syntax.</p>
        <div class="guided-intro"><strong>Describe what happened.</strong><p>Who was involved? What happened? Who or what was affected? Add any other details that matter. Eru will prepare the structured statement for you to review.</p></div>
        <form id="cbit-form">
          <div class="grid2"><div class="field"><label>Who or what is doing it?</label><input name="subject" required placeholder="e.g. ALICE, THE_DOG, RAIN"><p class="hint">The person, object, place, or thing the statement is about.</p></div><div class="field"><label>What are they doing, or what is happening?</label><input name="predicate" required placeholder="e.g. CHASE, FALL, CONTAIN"><p class="hint">Describe the action, relationship, or state. Use a concise uppercase concept.</p></div></div>
          <div class="grid2"><div class="field"><label>Who or what is affected?</label><input name="object" required placeholder="e.g. THE_CAT, THE_GROUND, WATER"><label class="check"><input type="checkbox" name="no_object"> There is no target or second thing involved</label><p class="hint">Choose this when the action does not involve a second participant. Eru will use the appropriate not-applicable marker.</p></div><div class="field"><label>Where or in what situation? (optional)</label><input name="context" placeholder="e.g. EXPERIMENT_2, STORY_17"></div></div>
          <div class="grid2"><div class="field"><label>Other information (optional)</label><input name="extra_role" placeholder="e.g. LOCATION, INSTRUMENT, RECIPIENT"><p class="hint">For example, where it happened, what was used, or another participant. Add the detail type and its value below.</p></div><div class="field"><label>What is that detail?</label><input name="extra_value" placeholder="e.g. SCHOOL, HAMMER, CAROL"></div></div>
          <div class="field"><label>When or how did it happen? (optional)</label><input name="modifier" placeholder="e.g. PAST, FUTURE"></div>
          <div class="grid2"><div class="field"><label>Frequency (optional)</label><select name="frequency"><option value="">Not specified</option><option>SOMETIMES</option><option>OCCASIONALLY</option><option>RARELY</option><option>OFTEN</option><option>FREQUENTLY</option><option>USUALLY</option><option>ALWAYS</option><option>NEVER</option></select></div><div class="field"><label>Prevalence (optional)</label><select name="prevalence"><option value="">Not specified</option><option>MOSTLY</option><option>MAINLY</option><option>PREDOMINANTLY</option></select></div></div>
          <div class="grid2"><div class="field"><label>Typed data kind (optional)</label><input name="data_kind" placeholder="NUMBER, EQUATION, POINT, MATRIX"></div><div class="field"><label>Typed data value</label><textarea name="data_value" rows="2" placeholder='42, 2 * 2 = 4, or JSON such as {"frame":"MAP","coordinates":[3,4],"unit":"M"}'></textarea></div></div>
          <p class="hint">Frequency (such as SOMETIMES) describes how often an event occurs; prevalence (such as MOSTLY) describes a majority within the relevant group. They are separate from tense and do not imply exact percentages.</p>
          <label class="check"><input type="checkbox" name="asserted"> Add as a supported assertion</label>
          <div id="assertion-fields" class="grid2" hidden><div class="field"><label>Evidence source</label><input name="source" placeholder="experiment:sample-1"></div><div class="field"><label>Evidence confidence</label><input name="confidence" type="number" min="0" max="1" step="0.05" value="1"></div></div>
          <div class="actions"><button type="button" id="validate-cbit-button" class="secondary">Preview what Eru understood</button><button type="submit">Store CBit</button></div>
          <div id="cbit-preview" class="event" aria-live="polite" hidden></div>
        </form>
      </article>
      <article class="card simple-card" id="tell-card">
        <h2>Tell Erudite something</h2><p class="sub">Write one clear sentence. Erudite will save it only if it can understand the sentence.</p>
        <form id="text-form"><div class="field"><label>Your sentence</label><input name="text" required placeholder="The dog is an animal."></div><div class="grid2"><div class="field advanced-only"><label>Evidence source</label><input name="source" value="developer-workbench"></div><div class="field"><label></label><button type="submit">Try to save this sentence</button></div></div></form><p class="simple-help">This early prototype understands a limited set of sentence patterns. If it can’t parse your sentence, it will explain that; you can still explore the knowledge sources above.</p>
      </article>
      <article class="card advanced-only">
        <h2>Rules and inference</h2><p class="sub">Rules are explicit declarations. No relation is treated as transitive by default.</p>
        <form id="rule-form"><div class="rule-row"><div class="field"><label>Transitive predicate</label><input name="predicate" required value="IS_A"></div><button type="submit">Register category rule</button></div><p class="hint">Category rule uses positive KIND scope and EVERY quantification.</p></form>
        <div id="rules" class="rule-list">No rules registered.</div>
        <div class="grid2" style="margin-top:12px"><div class="field"><label>Inference budget (new conclusions)</label><input id="budget" type="number" min="1" value="1000"></div><div class="field"><label></label><button id="infer-button" type="button">Run inference</button></div></div>
      </article>
      <article class="card advanced-only">
        <h2>Inspect and compare</h2><p class="sub">Look up canonical facts and follow their evidence or derivation chains.</p>
        <div class="grid2"><div class="field"><label>Proposition ID</label><input id="inspect-id" placeholder="paste proposition ID"></div><div class="field"><label></label><button id="inspect-button" type="button">Inspect and explain</button></div></div>
        <div class="grid2"><div class="field"><label>Compare ID A</label><input id="compare-a" placeholder="proposition ID"></div><div class="field"><label>Compare ID B</label><input id="compare-b" placeholder="proposition ID"></div></div>
        <button id="compare-button" class="secondary" type="button">Compare CBits</button>
      </article>
      <article class="card advanced-only" id="hypotheses-card">
        <h2>Hypothesis lab</h2><p class="sub">Candidates stay separate from established propositions. Evidence changes their review state; confirmation or rejection is explicit.</p>
        <form id="hypothesis-form"><div class="grid2"><div class="field"><label>Target kind</label><input name="target_kind" required value="PREDICATE"></div><div class="field"><label>Target ID or symbol</label><input name="target_id" required placeholder="GLORP"></div></div><div class="field"><label>Candidate interpretation</label><input name="interpretation" required placeholder="may describe an object exchange"></div><div class="field"><label>Context (optional)</label><input name="context" placeholder="story-17"></div><button type="submit">Create candidate</button></form>
      </article>
      <article class="card advanced-only">
        <h2>All reasoning APIs</h2>
        <p class="sub">Use the same typed DeveloperInterface behind this workbench for quantitative/spatial reasoning, learning, planning, creativity, social reasoning, self-reasoning, emotions, and communication. Candidates and plans keep their documented review-only boundaries.</p>
        <form id="tool-form">
          <div class="field"><label>Find an operation</label><input id="tool-search" type="search" placeholder="Search planning, emotion, quantity…"></div>
          <div class="field"><label>Operation</label><select id="tool-operation" name="operation" required><option value="">Loading available operations…</option></select></div>
          <div id="tool-description" class="hint">Select an operation to see its purpose and required JSON arguments.</div>
          <div class="field" style="margin-top:10px"><label>Arguments (JSON object)</label><textarea id="tool-arguments" name="arguments" spellcheck="false" placeholder="Select an operation to load its argument template"></textarea></div>
          <button type="submit">Run reasoning operation</button>
        </form>
      </article>
    </section>
    <aside class="stack">
      <article class="card simple-card" id="knowledge-card"><h2>What Erudite has saved</h2><p class="sub">Things you have chosen to add, plus where that information came from. Looking things up does not add them automatically.</p><div class="table-wrap"><table><thead><tr><th>Statement</th><th>What we know</th><th>ID</th></tr></thead><tbody id="facts"><tr><td class="empty" colspan="3">Nothing saved yet. Try importing a connection from the everyday knowledge search.</td></tr></tbody></table></div></article>
      <article class="card advanced-only"><h2>Review candidates</h2><p class="sub">Possibilities awaiting review, not confirmed knowledge.</p><div id="hypotheses"><div class="empty">No candidates to review.</div></div></article>
      <article class="card simple-card" id="output-card"><h2>What just happened?</h2><p class="sub">Results and explanations from your last action will appear here.</p><div id="output" class="empty">Ready when you are. Start with a word search or try a worked example.</div></article>
      <article class="card advanced-only"><h2>Workspace backups</h2><p class="sub">Download or restore a portable copy of your saved workspace.</p><p id="persistence-status" class="hint">Checking local save status…</p><div class="actions"><a class="button secondary" href="/api/snapshot">Download JSON snapshot</a><button id="restore-button" class="secondary" type="button">Restore pasted snapshot</button><button id="reset-button" class="warn" type="button">Reset saved workspace</button></div><div class="field" style="margin-top:12px"><label>Snapshot JSON to restore</label><textarea id="snapshot-input" placeholder="Paste a downloaded snapshot here"></textarea></div></article>
    </aside>
  </div>
</main>
<div id="notice" class="notice"></div>
<script>
const $=s=>document.querySelector(s); const output=$('#output');
function showNotice(message,error=false){const n=$('#notice');n.textContent=message;n.className='notice'+(error?' error':'');n.style.display='block';setTimeout(()=>n.style.display='none',4000)}
function humanLabel(value){return value.replaceAll('_',' ').replace(/\b\w/g,char=>char.toUpperCase())}
function appendReadable(parent,value,depth=0){if(value===null){parent.append(document.createTextNode('Not provided'));return}if(typeof value==='boolean'){parent.append(document.createTextNode(value?'Yes':'No'));return}if(typeof value==='string'||typeof value==='number'){const labels={EQUAL:'Equal',LESS:'Less than',GREATER:'Greater than',SUPPORTED:'Supported',INFERRED:'Inferred',UNKNOWN:'Unknown',CHALLENGED:'Challenged',CONFLICTING:'Conflicting',PLANNED:'Planned',BLOCKED:'Blocked',CANDIDATE:'Candidate',CONFIRMED:'Confirmed',REJECTED:'Rejected',POSITIVE:'Positive',NEGATIVE:'Negative',MIXED:'Mixed',NEUTRAL:'Neutral'};const text=String(value);parent.append(document.createTextNode(labels[text]||text.replaceAll('_',' ')));return}if(Array.isArray(value)){if(!value.length){parent.append(document.createTextNode('None'));return}const list=document.createElement('ul');for(const item of value.slice(0,8)){const row=document.createElement('li');appendReadable(row,item,depth+1);list.append(row)}if(value.length>8){const row=document.createElement('li');row.textContent=`And ${value.length-8} more`;list.append(row)}parent.append(list);return}if(typeof value==='object'){const entries=Object.entries(value);if(!entries.length){parent.append(document.createTextNode('No details'));return}const list=document.createElement('ul');for(const [key,item] of entries.slice(0,12)){if(/(^|_)(id|ids|evidence|proof|explanation|trace|raw|inputs?)($|_)/i.test(key))continue;const row=document.createElement('li');const label=document.createElement('strong');label.textContent=humanLabel(key)+': ';row.append(label);if(/sources?$/i.test(key)&&Array.isArray(item)){row.append(document.createTextNode(`${item.length} source claim${item.length===1?'':'s'} linked`))}else if(depth<2)appendReadable(row,item,depth+1);else row.append(document.createTextNode(typeof item==='object'?'See technical details':String(item)));list.append(row)}if(!list.childElementCount){parent.append(document.createTextNode('See technical details for IDs and proof records.'))}else parent.append(list);return}parent.append(document.createTextNode(String(value)))}
function showResult(title,data){output.className='event';const strong=document.createElement('strong');strong.textContent=title;const readable=document.createElement('div');readable.className='readable';const heading=document.createElement('h3');heading.textContent=data&&typeof data==='object'&&data.takeaway?'What this example shows':'In plain language';readable.append(heading);if(data&&typeof data==='object'&&data.takeaway){const takeaway=document.createElement('p');takeaway.textContent=data.takeaway;readable.append(takeaway);if(Array.isArray(data.actions)&&data.actions.length){const actionHeading=document.createElement('h3');actionHeading.textContent='What happened';readable.append(actionHeading);const actions=document.createElement('ol');for(const action of data.actions){const item=document.createElement('li');item.textContent=action;actions.append(item)}readable.append(actions)}if(data.results){const resultHeading=document.createElement('h3');resultHeading.textContent='Key results';readable.append(resultHeading);appendReadable(readable,data.results)}}else{const sentence=document.createElement('p');sentence.textContent=typeof data==='string'?data:'This operation completed. The returned values are summarized below; technical IDs and traces are available in the expanded record.';readable.append(sentence);appendReadable(readable,data)}const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent='Technical details (JSON)';const pre=document.createElement('pre');pre.textContent=typeof data==='string'?data:JSON.stringify(data,null,2);details.append(summary,pre);output.replaceChildren(strong,readable,details)}
function setPageMode(mode){const simple=mode==='simple';document.querySelector('main').classList.toggle('simple-mode',simple);$('#simple-mode-button').setAttribute('aria-pressed',String(simple));$('#advanced-mode-button').setAttribute('aria-pressed',String(!simple));try{localStorage.setItem('eru-workbench-mode',mode)}catch{}}
function loadPageMode(){let mode='simple';try{mode=localStorage.getItem('eru-workbench-mode')==='advanced'?'advanced':'simple'}catch{}setPageMode(mode)}
function renderDatasetStatus(result){const root=$('#dataset-status');root.replaceChildren();for(const dataset of result.datasets){const item=document.createElement('span');item.className='dataset-pill '+(dataset.ready?'ready':'missing');item.textContent=dataset.ready?`${dataset.name} ${dataset.release} · ${Number(dataset.items).toLocaleString()} entries ready`:`${dataset.name} · not available`;root.append(item)}const commonsense=result.datasets.find(item=>item.name==='ConceptNet');const message=$('#conceptnet-status');if(commonsense?.ready)message.textContent=`Everyday knowledge is ready: ${Number(commonsense.items).toLocaleString()} English connections are available to search.`;else message.textContent=commonsense?.message||'Everyday knowledge is not currently available.'}
async function loadDatasetStatus(){try{renderDatasetStatus(await request('/api/knowledge/status'))}catch(error){$('#dataset-status').textContent='Could not check the local knowledge collections.';$('#conceptnet-status').textContent='Could not check whether everyday knowledge is available.'}}
function renderConceptNetSearch(result){showResult('Everyday connections',result);const readable=output.querySelector('.readable');const summary=document.createElement('p');summary.textContent=`Showing ${result.result_count.toLocaleString()} connections. There are ${result.all_direct_assertions.toLocaleString()} direct connections for this word in total.`;readable.prepend(summary);const list=document.createElement('div');for(const assertion of result.assertions.slice(0,40)){const card=document.createElement('div');card.className='assertion-card';const statement=document.createElement('p');statement.textContent=`${assertion.start_term} — ${humanLabel(assertion.predicate)} → ${assertion.end_term}`;const source=document.createElement('p');source.className='hint';source.textContent='From ConceptNet · contributed reference information';const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent='Save this connection';button.onclick=async()=>{button.disabled=true;try{const imported=await request('/api/conceptnet/import',{assertion_uri:assertion.assertion_uri});showResult('Connection saved to your workspace',imported);await refresh()}catch(error){button.disabled=false;showNotice(error.message,true)}};card.append(statement,source,button);list.append(card)}if(result.assertions.length>40){const note=document.createElement('p');note.className='hint';note.textContent=`Showing the first 40 displayed connections here; search with a relation or lower result count to narrow the list.`;list.append(note)}readable.append(list)}
async function request(path,body){const response=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});let result;try{result=await response.json()}catch{result={error:'Server returned an invalid response'}}if(!response.ok)throw new Error(result.error||response.statusText);return result}
function values(form){return Object.fromEntries(new FormData(form).entries())}
function renderState(state){const body=$('#facts');body.replaceChildren();if(!state.propositions.length){const row=body.insertRow();const cell=row.insertCell();cell.colSpan=3;cell.className='empty';cell.textContent='Nothing saved yet. Try importing a connection from the everyday knowledge search.'}for(const fact of state.propositions){const row=body.insertRow();const statement=row.insertCell();statement.className='statement-cell';statement.textContent=fact.display_statement||fact.statement;const status=row.insertCell();const labels={SUPPORTED:'Supported by a source',INFERRED:'Derived by a rule',UNKNOWN:'Not checked',CHALLENGED:'A source challenges this',CONFLICTING:'Sources disagree'};const source=(fact.evidence_sources||[]).join(', ');status.textContent=(labels[fact.assessment]||fact.assessment)+(source?' · '+source:'');status.className=fact.assessment==='UNKNOWN'?'unknown':'status';const id=row.insertCell();const code=document.createElement('code');code.textContent=fact.id;code.className='id';code.title='Click to inspect';code.style.cursor='pointer';code.onclick=()=>{$('#inspect-id').value=fact.id;$('#inspect-button').click()};id.append(code)}
 const ruleBox=$('#rules');ruleBox.replaceChildren();if(!state.rules.length){ruleBox.textContent='No rules registered.'}else for(const rule of state.rules){const tag=document.createElement('span');tag.textContent=rule;ruleBox.append(tag)}
 const hypBox=$('#hypotheses');hypBox.replaceChildren();if(!state.hypotheses.length){hypBox.textContent='No hypotheses created.';hypBox.className='empty'}else{hypBox.className='';for(const h of state.hypotheses){const box=document.createElement('div');box.className='event';const title=document.createElement('strong');title.textContent=h.target_kind+' '+h.target_id+' · '+h.status;const desc=document.createElement('div');desc.textContent=h.interpretation;const id=document.createElement('div');id.className='id';id.textContent=h.id;box.append(title,desc,id);hypBox.append(box)}}
 const persistence=$('#persistence-status');persistence.textContent=!state.persistence.enabled?'Autosave is not configured for this workbench instance.':state.persistence.saved?'Autosaved locally to '+state.persistence.path:'Will autosave locally to '+state.persistence.path+' after the first workspace change.'}
async function refresh(){try{renderState(await request('/api/state'))}catch(e){showNotice(e.message,true)}}
async function loadScenarios(){try{const items=await request('/api/scenarios');const root=$('#scenarios');root.replaceChildren();for(const item of items){const card=document.createElement('div');card.className='event';const title=document.createElement('strong');title.textContent=item.name;const purpose=document.createElement('div');purpose.textContent=item.purpose;purpose.style.margin='4px 0 8px';const button=document.createElement('button');button.type='button';button.textContent='Run scenario';button.onclick=async()=>{button.disabled=true;button.textContent='Running…';try{const result=await request('/api/scenarios/run',{id:item.id});showResult('Guided scenario: '+item.name,result)}catch(error){showNotice(error.message,true)}finally{button.disabled=false;button.textContent='Run scenario'}};card.append(title,purpose,button);root.append(card)}}catch(error){showNotice(error.message,true)}}
let toolCatalog=[];
function renderTools(){const select=$('#tool-operation');const query=$('#tool-search').value.trim().toLowerCase();const selected=select.value;select.replaceChildren();const prompt=document.createElement('option');prompt.value='';prompt.textContent='Choose a reasoning operation';select.append(prompt);for(const tool of toolCatalog){if(query&&!(`${tool.name} ${tool.description}`.toLowerCase().includes(query)))continue;const option=document.createElement('option');option.value=tool.name;option.textContent=tool.name;select.append(option)}if([...select.options].some(option=>option.value===selected))select.value=selected;else describeTool()}
async function loadTools(){try{toolCatalog=await request('/api/tools');renderTools()}catch(error){showNotice(error.message,true)}}
function describeTool(){const selected=toolCatalog.find(tool=>tool.name===$('#tool-operation').value);const description=$('#tool-description');if(!selected){description.textContent='Select an operation to see its purpose and required JSON arguments.';$('#tool-arguments').value='';return}description.textContent=(selected.description||'No additional description.')+'\nArguments: '+JSON.stringify(selected.parameters);$('#tool-arguments').value=JSON.stringify(selected.arguments_template,null,2)}
$('#tool-operation').addEventListener('change',describeTool);
$('#tool-search').addEventListener('input',renderTools);
$('#tool-form').addEventListener('submit',async e=>{e.preventDefault();const operation=$('#tool-operation').value;try{const args=JSON.parse($('#tool-arguments').value||'{}');if(!args||Array.isArray(args)||typeof args!=='object')throw new Error('Arguments must be a JSON object.');const result=await request('/api/tools/invoke',{operation,arguments:args});showResult('Reasoning operation: '+operation,result);await refresh()}catch(error){showNotice(error.message,true)}});
$('#lexicon-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/lexicon/lookup',values(e.currentTarget));showResult('Open English WordNet lookup',result)}catch(error){showNotice(error.message,true)}});
$('#conceptnet-form').addEventListener('submit',async e=>{e.preventDefault();const bulk=$('#conceptnet-import-all');bulk.hidden=true;try{const form=values(e.currentTarget);form.limit=Number(form.limit||25);const result=await request('/api/conceptnet/search',form);renderConceptNetSearch(result);if(result.all_direct_assertions){bulk.dataset.term=result.input.term;bulk.dataset.count=result.all_direct_assertions;bulk.textContent=`Import all ${result.all_direct_assertions.toLocaleString()} direct connections for “${result.input.term}”`;bulk.hidden=false}}catch(error){showNotice(error.message,true)}});
$('#conceptnet-import-all').addEventListener('click',async e=>{const button=e.currentTarget;const term=button.dataset.term;const count=Number(button.dataset.count);if(!term||!Number.isSafeInteger(count)||count<1){showNotice('Search a term with direct assertions first.',true);return}if(!confirm(`Import all ${count.toLocaleString()} direct ConceptNet assertions associated with “${term}”? These are source claims, not verified facts, and the import may take a while.`))return;button.disabled=true;button.textContent='Importing all direct assertions…';try{const result=await request('/api/conceptnet/import-all',{term});showResult('All direct ConceptNet assertions imported',result);await refresh()}catch(error){showNotice(error.message,true)}finally{button.disabled=false;button.textContent=`Import all ${count.toLocaleString()} direct assertions for “${term}”`}});
function appendFeedbackControls(row,item){const panel=document.createElement('div');panel.className='assertion-card';const heading=document.createElement('strong');heading.textContent='Teach Erudite about this prediction';panel.append(heading);const strengthLabel=document.createElement('label');strengthLabel.textContent='Feedback strength';strengthLabel.style.display='block';strengthLabel.style.marginTop='8px';const strength=document.createElement('select');for(const [value,label] of [['light','A little'],['medium','Moderately'],['strong','Strongly']]){const option=document.createElement('option');option.value=value;option.textContent=label;strength.append(option)}strengthLabel.append(strength);panel.append(strengthLabel);const rationale=document.createElement('textarea');rationale.placeholder='Explain why the conclusion or reasoning is right/wrong. Required.';rationale.setAttribute('aria-label','Why this conclusion or reasoning is right or wrong');rationale.style.minHeight='64px';panel.append(rationale);const actions=document.createElement('div');actions.className='actions';actions.style.marginTop='8px';for(const [kind,direction,label] of [['conclusion','positive','Conclusion is supported'],['conclusion','negative','Challenge conclusion'],['reasoning','positive','Reasoning was helpful'],['reasoning','negative','Reasoning was unhelpful']]){const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent=label;button.addEventListener('click',async()=>{if(!rationale.value.trim()){showNotice('Please explain why/how before sending feedback.',true);rationale.focus();return}button.disabled=true;try{const payload={kind,direction,statement:item.text,strength:strength.value,rationale:rationale.value.trim()};if(kind==='reasoning'){payload.hypothesis_id=item.hypothesis_id;payload.strategy=item.strategy}const result=await request('/api/cbit/feedback',payload);showNotice(result.message);const response=document.createElement('div');response.className='hint';response.textContent=result.message;panel.append(response);await refresh()}catch(error){showNotice(error.message,true)}finally{button.disabled=false}});actions.append(button)}panel.append(actions);row.append(panel)}
$('#cbit-talk-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const input=form.elements.cbit;
  const history=$('#cbit-talk-history');
  const turn=document.createElement('div');
  turn.className='event';
  const prompt=document.createElement('p');
  const speaker=document.createElement('strong');
  speaker.textContent='You';
  prompt.append(speaker,document.createElement('br'),document.createTextNode(input.value));
  const reply=document.createElement('p');
  reply.textContent='Erudite is thinking…';
  turn.append(prompt,reply);
  history.append(turn);
  const button=form.querySelector('button[type=submit]');
  button.disabled=true;
  try{
    const result=await request('/api/cbit/talk',{cbit:input.value});
    reply.textContent=result.response||result.message;
    if(result.reasoning){
      const basis=document.createElement('span');
      basis.className='hint';
      basis.textContent='Why: '+result.reasoning;
      reply.append(document.createElement('br'),basis);
    }
    for(const [title,items] of [
      ['Derived CBITs',result.derived],
      ['Related stored CBITs',result.related],
      ['Matching CBITs',result.matches],
      ['Candidates',result.candidates],
      ['Provisional conclusions',result.predictions],
      ['Hypothetical plans',result.plans]
    ]){
      if(!items?.length)continue;
      const heading=document.createElement('h3');
      heading.textContent=title;
      const list=document.createElement('ul');
      for(const item of items){
        const row=document.createElement('li');
        const label=document.createElement(item.cbit?'code':'span');
        label.textContent=item.cbit||item.text||JSON.stringify(item);
        row.append(label);
        if(item.assessment)row.append(document.createTextNode(
          ` — ${item.assessment}; ${item.evidence?.length
            ?item.evidence.map(evidence=>`${evidence.stance} from ${evidence.source}`).join('; ')
            :'no direct evidence'}`
        ));
        if(item.evidence_balance){
          const balance=document.createElement('div');
          balance.className='hint';
          balance.textContent=`Confidence balance — direct support ${item.evidence_balance.supporting}, challenge ${item.evidence_balance.challenging}; derivation ${item.evidence_balance.derivation} (total support ${item.evidence_balance.total_supporting})`;
          row.append(balance);
        }
        if(item.detail){
          const detail=document.createElement('div');
          detail.textContent=item.detail;
          row.append(detail);
        }
        if(item.explanation?.steps?.length){
          const explanation=document.createElement('div');
          explanation.textContent='Reasoning: '+item.explanation.steps.join(' ');
          row.append(explanation);
        }
        if(item.explanation?.uncertainty?.length){
          const uncertainty=document.createElement('div');
          uncertainty.textContent='Uncertainty: '+item.explanation.uncertainty.join(' ');
          row.append(uncertainty);
        }
        if(title==='Provisional conclusions')appendFeedbackControls(row,item);
        list.append(row);
      }
      turn.append(heading,list);
    }
    if(result.changed||result.derived?.length||result.related?.length||result.matches?.length)
      await refresh();
  }catch(error){
    reply.textContent='I could not process that CBIT: '+error.message;
    reply.style.color='var(--red)';
  }finally{
    button.disabled=false;
  }
});
$('#native-base-form').addEventListener('submit',async e=>{e.preventDefault();const button=e.currentTarget.querySelector('button');button.disabled=true;button.textContent='Loading and searching…';try{const result=await request('/api/native-cbit/search',values(e.currentTarget));showResult('Native CBit database search',result);const actions=document.createElement('section');const heading=document.createElement('h3');heading.textContent='Add sourced CBits to your workspace';const note=document.createElement('p');note.textContent='Only import a CBit after reviewing the sense and source relation. The source attribution and evidence are retained.';actions.append(heading,note);let actionCount=0;for(const concept of result.results||[])for(const cbit of concept.cbits||[]){const button=document.createElement('button');button.type='button';button.className='secondary';button.textContent='Import '+cbit.predicate+' · '+concept.concept;button.style.margin='4px';button.onclick=async()=>{button.disabled=true;try{const imported=await request('/api/native-cbit/import',{cbit_id:cbit.id});showResult('WordNet CBit imported into the editable workspace',imported);await refresh()}catch(error){button.disabled=false;showNotice(error.message,true)}};actions.append(button);actionCount++}if(actionCount)output.querySelector('.readable').append(actions)}catch(error){showNotice(error.message,true)}finally{button.disabled=false;button.textContent='Find CBit concepts'}});
async function loadNativeSenses(termName){const form=$('#native-category-form');const term=form.elements[termName].value.trim();const select=form.elements[termName==='term'?'subject_sense':'category_sense'];if(!term){showNotice('Enter a word first.',true);return}try{const result=await request('/api/native-cbit/senses',{term});select.replaceChildren();if(!result.senses.length){const option=document.createElement('option');option.value='';option.textContent='No senses found';select.append(option);select.disabled=true;showNotice(`No senses found for “${term}”.`);return}const prompt=document.createElement('option');prompt.value='';prompt.textContent='Choose the intended sense';select.append(prompt);for(const sense of result.senses){const option=document.createElement('option');option.value=sense.id;option.dataset.label=sense.label;option.textContent=sense.lexical_form+' — '+sense.label+(sense.description?' — '+sense.description:'');select.append(option)}select.disabled=false;select.selectedIndex=0;if(result.match_type==='prefix')showNotice(`No exact entry; showing prefix matches: ${result.suggested_terms.slice(0,5).join(', ')}`)}catch(error){showNotice(error.message,true)}}
document.querySelectorAll('[data-load-senses]').forEach(button=>button.addEventListener('click',()=>loadNativeSenses(button.dataset.loadSenses)));
['term','category'].forEach(name=>$('#native-category-form').elements[name].addEventListener('change',()=>loadNativeSenses(name)));
$('#native-category-form').addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget;const action=e.submitter?.value||'ask';const subject=form.elements.subject_sense.selectedOptions[0]?.dataset.label||form.elements.term.value.trim();const object=form.elements.category_sense.selectedOptions[0]?.dataset.label||form.elements.category.value.trim();const predicate=form.elements.predicate.value.trim();try{if(action==='tell'){const result=await request('/api/assert-cbit',{subject,predicate,object,source:'developer-workbench:user-entered-cbit',confidence:1});showResult('CBit added to your session workspace',result);await refresh();return}const result=await request('/api/native-cbit/ask',{subject_id:form.elements.subject_sense.value,object_id:form.elements.category_sense.value,predicate});showResult('Native CBit database answer',result)}catch(error){showNotice(error.message,true)}});
function setupToolNavigation(){
  const groups={
    create:['cbit-form'],
    talk:['cbit-talk-card'],
    explore:['lexicon-card','conceptnet-card','native-category-form','native-base-form'],
    reason:['scenarios-card','rule-form','inspect-button','hypothesis-form','tool-form'],
    memory:['knowledge-card','hypotheses-card','snapshot-card','output-card','snapshot-input']
  };
  const cards=[...document.querySelectorAll('main article.card')];
  const translationCard=document.querySelector('#english-translation-card');
  cards.forEach(card=>{
    const id=card.id;
    const form=card.querySelector('form');
    let section='home';
    for(const [name,selectors] of Object.entries(groups)){
      if(selectors.some(selector=>id===selector||form?.id===selector||card.querySelector('#'+CSS.escape(selector)))){section=name;break}
    }
    if(card.querySelector('#cbit-form')) section='create';
    if(card.querySelector('#cbit-talk-card')) section='talk';
    if(card.id==='tell-card') section='reason';
    if(card.querySelector('#snapshot-input')) section='memory';
    card.dataset.toolSection=section;
  });
  const welcome=document.querySelector('.welcome');
  if(welcome) welcome.dataset.toolSection='home';
  const output=document.querySelector('#output-card');
  if(output) output.dataset.toolSection='memory';
  const nav=[...document.querySelectorAll('[data-tool-section]')];
  function activate(section){
    nav.forEach(button=>button.setAttribute('aria-current',String(button.dataset.toolSection===section?'page':'false')));
    // Each tab is a workspace. Home is a dashboard, not a shortcut to every
    // tool on one long page.
    cards.forEach(card=>card.classList.toggle('tool-section-hidden',card.dataset.toolSection!==section));
    if(welcome) welcome.classList.toggle('tool-section-hidden',section!=='home');
    if(translationCard) translationCard.classList.toggle('tool-section-hidden',section!=='reason');
    const target=document.querySelector('main');
    if(target) target.scrollIntoView({behavior:'auto',block:'start'});
  }
  nav.forEach(button=>button.addEventListener('click',()=>activate(button.dataset.toolSection)));
  activate('home');
}
function cbitLabel(value){return String(value||'').trim().toUpperCase().replace(/\\s+/g,'_')}
function buildCbitDraft(form){
  const v=values(form);
  const noObject=form.elements.no_object.checked;
  const required=noObject?[v.subject,v.predicate]:[v.subject,v.predicate,v.object];
  if(required.some(item=>!String(item||'').trim())) throw new Error('Subject, predicate, and object are required.');
  const fields=[cbitLabel(v.subject),cbitLabel(v.predicate),noObject?'NOTAPPLICABLEPARTCBIT':cbitLabel(v.object)];
  if(v.extra_role||v.extra_value){
    if(!v.extra_role||!v.extra_value) throw new Error('Enter both the extra role and extra value, or leave both blank.');
    fields.push('FOURTH='+cbitLabel(v.extra_role)+':'+cbitLabel(v.extra_value));
  }
  if(v.modifier) fields.push('MODIFIER='+cbitLabel(v.modifier));
  if(v.frequency) fields.push('FREQUENCY='+cbitLabel(v.frequency));
  if(v.prevalence) fields.push('PREVALENCE='+cbitLabel(v.prevalence));
  if(v.data_kind){
    if(!v.data_value) throw new Error('Typed data needs a value.');
    const kind=cbitLabel(v.data_kind);
    const raw=['NUMBER','EQUATION'].includes(kind)?v.data_value.trim():v.data_value.trim();
    fields.push('DATA='+kind+':'+raw);
  }else if(v.data_value) throw new Error('Enter a typed data kind for the data value.');
  const tuple='('+fields.join(' ')+')';
  return v.context?'context='+JSON.stringify(v.context.trim())+' '+tuple:tuple;
}
$('#validate-cbit-button').addEventListener('click',async()=>{
  const box=$('#cbit-preview');
  box.hidden=false;
  try{
    const draft=buildCbitDraft($('#cbit-form'));
    box.replaceChildren();
    const code=document.createElement('pre');code.textContent=draft;box.append(code);
    const result=await request('/api/cbit/validate',{cbit:draft});
    const summary=document.createElement('p');
    summary.textContent='Syntax valid. '+(result.predicate_seen_in_workspace?'Predicate has appeared in this workspace.':'Predicate has not appeared in this workspace yet.')+' Exact existing matches: '+result.exact_matches+'. No knowledge was stored.';
    box.append(summary);
    const caveat=document.createElement('p');caveat.textContent=result.interpretation;box.append(caveat);
  }catch(error){box.textContent=error.message;showNotice(error.message,true)}
});
$('#cbit-form [name=no_object]').addEventListener('change',e=>{const field=$('#cbit-form [name=object]');field.disabled=e.target.checked;field.required=!e.target.checked;field.value=e.target.checked?'NOTAPPLICABLEPARTCBIT':'';});
$('#cbit-form [name=asserted]').addEventListener('change',e=>$('#assertion-fields').hidden=!e.target.checked);
$('#cbit-form').addEventListener('submit',async e=>{e.preventDefault();const f=e.currentTarget;const v=values(f);const asserted=f.elements.asserted.checked;const payload={subject:v.subject,predicate:v.predicate,object:f.elements.no_object.checked?'NOTAPPLICABLEPARTCBIT':v.object,context:v.context||null,extra_role:v.extra_role||null,extra_value:v.extra_value||null,modifier:v.modifier||null,frequency:v.frequency||null,prevalence:v.prevalence||null,data_kind:v.data_kind||null,data_value:v.data_value||null};try{const result=await request(asserted?'/api/assert-cbit':'/api/observe',{...payload,source:v.source||'developer-workbench',confidence:Number(v.confidence||1)});showResult(asserted?'Assertion recorded':'Structure observed',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#text-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/assert-text',values(e.currentTarget));showResult('Text promotion result',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#rule-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/register-category-rule',values(e.currentTarget));showResult('Rule registered',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#infer-button').onclick=async()=>{try{const result=await request('/api/infer',{max_inferences:Number($('#budget').value||1000)});showResult(result.converged?'Inference converged':'Inference stopped: '+result.stopped_reason,result);await refresh()}catch(err){showNotice(err.message,true)}};
$('#inspect-button').onclick=async()=>{try{const result=await request('/api/inspect',{id:$('#inspect-id').value.trim()});showResult('Proposition inspection and explanation',result)}catch(err){showNotice(err.message,true)}};
$('#compare-button').onclick=async()=>{try{const result=await request('/api/compare',{left_id:$('#compare-a').value.trim(),right_id:$('#compare-b').value.trim()});showResult('CBit comparison',result)}catch(err){showNotice(err.message,true)}};
$('#hypothesis-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/hypothesize',values(e.currentTarget));showResult('Hypothesis candidate created',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#restore-button').onclick=async()=>{try{const payload=JSON.parse($('#snapshot-input').value);const result=await request('/api/restore',payload);showResult('Snapshot restored',result);await refresh()}catch(err){showNotice(err.message,true)}};
$('#reset-button').onclick=async()=>{if(!confirm('Replace the autosaved local workspace with a new empty workspace? Download a snapshot first if you need the current data.'))return;try{const result=await request('/api/reset',{});showResult('Saved workspace reset',result);await refresh()}catch(err){showNotice(err.message,true)}};
$('#mathematics-cbit-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const button=$('#mathematics-cbit-submit'), panel=$('#mathematics-cbit-result');
  button.disabled=true;button.textContent='Reading CBits and checking evidence…';
  try{
    const result=await request('/api/mathematics/solve-cbit',{relationship_cbit_id:e.currentTarget.elements.relationship_cbit_id.value.trim()});
    panel.hidden=false;panel.className='event';panel.replaceChildren();
    const heading=document.createElement('strong');heading.textContent=result.verified?'CBit calculation solved and verified':'Calculation needs review';panel.append(heading);
    const equation=document.createElement('p');equation.textContent=result.relationship+': '+result.expression+' = '+result.result+' '+result.result_unit;panel.append(equation);
    const operands=document.createElement('ul');
    result.operand_roles.forEach((role,index)=>{const row=document.createElement('li');row.textContent=role+': '+result.operand_values[index]+' '+result.operand_units[index]+' (CBit '+result.operand_cbit_ids[index]+')';operands.append(row)});
    panel.append(operands);
    const trace=document.createElement('ol');
    for(const step of result.calculation_steps){const row=document.createElement('li');row.textContent=step.operands.join(' '+step.operator+' ')+' = '+step.result;trace.append(row)}
    panel.append(trace);
    const check=document.createElement('p');check.textContent='Evidence and calculation replay: '+(result.verified?'passed':'failed');panel.append(check);
    const derived=document.createElement('p');derived.textContent='Derived result CBit: '+result.result_cbit_id+' (HAS_MATHEMATICAL_RESULT)';panel.append(derived);
    const status=document.createElement('p');status.textContent='Knowledge status: '+result.knowledge_status+'; assessment: '+result.knowledge_assessment+'. Direct evidence records: '+result.direct_evidence_count+'. This remains provisional until reviewed.';panel.append(status);
    const source=document.createElement('p');source.className='hint';source.textContent='Derivation '+result.derivation_id+' links the result to relationship CBit '+result.relationship_cbit_id+' and all operand CBits and evidence. The calculation trace is stored in the result CBit DATA.';panel.append(source);
  }catch(error){panel.hidden=false;panel.className='event unknown';panel.textContent=error.message}
  finally{button.disabled=false;button.textContent='Reason from CBits and calculate'}
});
$('#mathematics-expression-cbit-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const button=$('#mathematics-expression-cbit-submit'), panel=$('#mathematics-expression-cbit-result');
  button.disabled=true;button.textContent='Checking evidence and solving…';
  try{
    const result=await request('/api/mathematics/solve-cbit-expression',values(e.currentTarget));
    panel.hidden=false;panel.className='event';panel.replaceChildren();
    const heading=document.createElement('strong');heading.textContent=result.verified?'CBit mathematics solved and verified':'Result needs review';panel.append(heading);
    const data=result.result_data||{};
    const trace=document.createElement('section');trace.className='math-reasoning-trace';
    const question=document.createElement('p');
    if(data.kind==='EQUATION') question.textContent='Question Eru is answering: Which value(s) of '+data.variable+' make this equation true?';
    else if(data.kind==='LINEAR_SYSTEM') question.textContent='Question Eru is answering: Which values satisfy every equation in this system at the same time?';
    else if(data.kind==='LINEAR_INEQUALITY'||data.kind==='QUADRATIC_INEQUALITY') question.textContent='Question Eru is answering: Which values of '+data.variable+' make this inequality true?';
    else if(data.kind==='EXPRESSION') question.textContent='Question Eru is answering: What value does this expression evaluate to with the supplied variables?';
    else question.textContent='Question Eru is answering: What does this supported mathematical CBit establish?';
    trace.append(question);
    const statement=document.createElement('pre');
    if(data.kind==='EQUATION') statement.textContent=data.equation;
    else if(data.kind==='LINEAR_SYSTEM') statement.textContent=(data.equations||[]).join('\\n');
    else if(data.kind==='LINEAR_INEQUALITY'||data.kind==='QUADRATIC_INEQUALITY') statement.textContent=data.inequality;
    else if(data.kind==='EXPRESSION') statement.textContent=data.expression;
    else statement.textContent='No displayable mathematical statement was returned.';
    trace.append(statement);
    const interpretation=document.createElement('p');
    if(data.kind==='EQUATION') interpretation.textContent='Eru parsed a degree '+data.degree+' equation and selected: '+data.method+'.';
    else if(data.kind==='LINEAR_SYSTEM') interpretation.textContent='Eru treated these equations as one simultaneous linear system. Method: '+data.method+'.';
    else if(data.kind==='LINEAR_INEQUALITY'||data.kind==='QUADRATIC_INEQUALITY') interpretation.textContent='Eru preserved the inequality direction and determined: '+data.solution_notation+'. Method: '+data.method+'.';
    else if(data.kind==='EXPRESSION') interpretation.textContent='Eru evaluated the parsed expression using the supplied variable assignments.';
    trace.append(interpretation);
    const answer=document.createElement('p');
    answer.textContent=data.kind==='EQUATION'?'Candidate solution(s): '+(data.solutions||[]).join(', '):
      data.kind==='LINEAR_SYSTEM'?'Simultaneous solution: '+Object.entries(data.solutions||{}).map(([name,value])=>name+' = '+value).join(', '):
      data.kind==='EXPRESSION'?'Calculated value: '+data.result:
      (data.kind==='LINEAR_INEQUALITY'||data.kind==='QUADRATIC_INEQUALITY')?'Solution set: '+data.solution_notation:'';
    trace.append(answer);
    const verification=document.createElement('p');verification.textContent='Mathematical verification: '+(data.verified?'passed':'not confirmed');trace.append(verification);
    panel.append(trace);
    const details=document.createElement('details');
    const summary=document.createElement('summary');summary.textContent='Show complete structured result data';
    const raw=document.createElement('pre');raw.textContent=JSON.stringify(data,null,2);
    details.append(summary,raw);panel.append(details);
    const derived=document.createElement('p');derived.textContent='Derived result CBit: '+result.result_cbit_id+' (HAS_MATHEMATICAL_RESULT)';panel.append(derived);
    const status=document.createElement('p');status.textContent='Assessment: '+result.knowledge_assessment+'; status: '+result.knowledge_status+'; direct evidence: '+result.direct_evidence_count+'. The result remains provisional until reviewed.';panel.append(status);
    const trace=document.createElement('p');trace.className='hint';trace.textContent='Derivation '+result.derivation_id+' links this result to source CBit '+result.source_cbit_id+'.';panel.append(trace);
  }catch(error){panel.hidden=false;panel.className='event unknown';panel.textContent=error.message}
  finally{button.disabled=false;button.textContent='Solve supported CBit'}
});
$('#mathematics-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const button=$('#mathematics-submit'), panel=$('#mathematics-result');
  button.disabled=true;button.textContent='Working through the equation…';
  try{
    const result=await request('/api/mathematics/solve',values(e.currentTarget));
    panel.hidden=false;panel.className='event';panel.replaceChildren();
    const heading=document.createElement('strong');
    heading.textContent=result.verified?'Solved and verified':'Solution needs review';panel.append(heading);
    const summary=document.createElement('p');
    summary.textContent='Solution: '+result.variable+' = '+result.solutions.join(' or ');panel.append(summary);
    const equation=document.createElement('p');equation.textContent='Normalized: '+result.normalized_equation;panel.append(equation);
    const list=document.createElement('ol');
    for(const item of result.steps){const row=document.createElement('li');const label=document.createElement('strong');label.textContent=item.title+': ';row.append(label,document.createTextNode(item.detail));list.append(row)}
    panel.append(list);
    const verify=document.createElement('p');verify.textContent='Substitution check: '+(result.verified?'passed':'failed');panel.append(verify);
    for(const check of result.verification){const row=document.createElement('p');row.textContent=result.variable+' = '+check.value+' → left '+check.left+'; right '+check.right+'; '+(check.verified?'equal':'not equal');panel.append(row)}
    const limits=document.createElement('p');limits.className='hint';limits.textContent='Method: '+result.method+'. '+result.limitations.join(' ');panel.append(limits);
  }catch(error){panel.hidden=false;panel.className='event unknown';panel.textContent=error.message}
  finally{button.disabled=false;button.textContent='Solve and show working'}
});
$('#english-translation-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.currentTarget;
  const resultBox=$('#english-translation-result');
  const sentence=form.elements.sentence.value.trim();
  resultBox.hidden=false;
  resultBox.textContent='Translating…';
  try{
    const result=await request('/api/translation/english-to-cbit',{
      sentence,
      advanced:form.elements.advanced.checked
    });
    resultBox.replaceChildren();
    const heading=document.createElement('strong');
    heading.textContent=result.translation_status==='TRANSLATED'?'Translation complete':'Needs review';
    resultBox.append(heading);
    if(result.cbit&&result.cbit.tuple){
      const cbit=document.createElement('pre');
      cbit.textContent=result.cbit.tuple;
      resultBox.append(cbit);
    }else{
      const message=document.createElement('p');
      message.textContent=(result.warnings||[]).join(' ')||'No CBit could be produced for this sentence.';
      resultBox.append(message);
    }
    if(form.elements.advanced.checked){
      const details=document.createElement('details');
      details.open=true;
      const summary=document.createElement('summary');
      summary.textContent='Advanced translation details';
      const pre=document.createElement('pre');
      pre.textContent=JSON.stringify(result,null,2);
      details.append(summary,pre);
      resultBox.append(details);
    }
  }catch(error){
    resultBox.textContent=error.message;
    showNotice(error.message,true);
  }
});
refresh();
loadScenarios();
loadTools();
loadDatasetStatus();
$('#simple-mode-button').addEventListener('click',()=>setPageMode('simple'));
$('#advanced-mode-button').addEventListener('click',()=>setPageMode('advanced'));
loadPageMode();
setupToolNavigation();
</script>
</body>
</html>"""


_TOOL_METHODS = frozenset({
    "observe", "assert_cbit", "add_evidence", "record_belief", "record_invention",
    "assert_text", "register_rule", "rules", "infer", "abduce", "induce_patterns",
    "register_action", "actions", "plan", "plan_all", "create_goal", "goals",
    "plan_goal_agenda", "evaluate_plan_risk", "evaluate_decisions", "replan",
    "record_quantity", "quantity_measurements", "compare_quantities", "add_quantities",
    "subtract_quantities", "ratio_quantities", "record_position", "spatial_positions",
    "compare_positions", "record_region", "spatial_regions", "point_within_region",
    "regions_overlap", "inspect", "evidence_summary", "uncertain_propositions",
    "explain", "polarity_conflicts", "compare", "hypothesize", "associate_concepts",
    "generate_ideas", "combine_concepts", "imagine", "create_design",
    "evaluate_design", "generate_design_alternatives", "assess_innovation",
    "recognize_intent_candidates", "record_perspective", "perspective",
    "propose_social_inference", "record_relationship", "relationships",
    "guide_conversation", "interpret_emotion_candidates", "remember_interaction",
    "negotiate", "record_reputation_rating", "reputation_summary",
    "introspect_proposition", "self_reflection_report",
    "record_self_model_candidate", "self_model",
    "assess_capability", "capability_assessments", "record_motivation",
    "evaluate_own_decision", "revise_self_model", "revise_belief",
    "record_emotional_state", "emotional_state_history", "interpret_emotional_signal",
    "form_preference", "record_motivation_state", "develop_interest",
    "motivation_conflicts", "suggest_emotional_regulation", "evaluate_motivated_decisions",
    "draft_factual_response", "answer_factual_query",
    "plan_communication",
    "run_reasoning_task", "run_reasoning_question", "run_reasoning_pattern_query",
    "reasoning_tasks", "reasoning_task",
    "resume_reasoning_task", "record_reasoning_operation_outcome",
    "communication_plan", "compare_hypotheses", "attach_hypothesis_evidence",
    "adjudicate_hypothesis", "record_feedback", "record_decision_outcome",
    "action_values", "recommend_action", "learn_rule_candidate", "analyze_error",
    "propose_transfer", "learning_gaps", "supersede_hypothesis",
})

_READ_ONLY_POST_ENDPOINTS = frozenset({
    "/api/scenarios/run", "/api/lexicon/lookup", "/api/translation/english-to-cbit", "/api/native-cbit/search",
    "/api/native-cbit/category", "/api/native-cbit/senses", "/api/native-cbit/ask",
    "/api/inspect", "/api/compare",
})

