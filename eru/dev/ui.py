"""Local browser workbench for developing and testing Eru reasoning."""

from __future__ import annotations

import argparse
import collections.abc
import inspect
import json
import threading
from dataclasses import MISSING, asdict, fields, is_dataclass
from decimal import Decimal
from enum import Enum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Union, get_args, get_origin, get_type_hints
from types import UnionType
from urllib.parse import urlparse
from uuid import uuid4

from eru.dev.interface import CBitInput, DeveloperInterface, PropositionRecord
from eru.dev.scenarios import list_scenarios, run_scenario
from eru.knowledge.core.reasoning_workspace import ReasoningWorkspace
from eru.knowledge.lexical_base import DEFAULT_DATABASE, OpenEnglishWordNet
from eru.knowledge.core.inference_rules import (
    category_transitivity_rule,
    transitivity_rule,
)
from eru.knowledge.core.deliberation import deliberate_on_query
from eru.knowledge.core.semantic_core import (
    Argument,
    EvidenceOrigin,
    EvidenceStance,
    FrequencyQualifier,
    Polarity,
    PrevalenceQualifier,
    ReferentId,
    PropositionId,
    Quantification,
    Scope,
)
from eru.knowledge.core.structured_data import (
    describe_structured_data,
    parse_structured_data,
)
from eru.knowledge.conceptnet_base import (
    ConceptNetEnglish,
    DEFAULT_DATABASE as DEFAULT_CONCEPTNET_DATABASE,
    concept_label,
)
from eru.knowledge.native_cbit_dataset import DEFAULT_OUTPUT
from eru.knowledge.native_cbit_index import NativeCBitIndex, normalize_lexical_form
from eru.knowledge.core.triple_rules import InferenceRun, Variable
from eru.runtime.cbit_conversation import (
    find_explicit_causal_links,
    find_explicit_causal_paths,
    find_supported_temporal_cycles,
    find_matching_cbits,
    find_matching_cbit_patterns,
    format_cbit,
    parse_context_prefix,
    parse_contextual_label,
    parse_cbit_query_pattern,
    parse_cbit_tuple,
)
from eru.runtime.cbit_response import plan_cbit_response, realize_simple_english
from eru.runtime.natural_questions import answer_natural_question
from eru.runtime.cbit_abduction import abduce_for_cbit, parse_abduction_rule
from eru.runtime.cbit_planning import parse_action_schema, parse_goals
from eru.runtime.cbit_imagination import imagine_from_cbit
from eru.runtime.cbit_question import answer_cbit_question, parse_cbit_question
from eru.runtime.counterfactual import (
    compare_assuming_absent,
    compare_assuming_replacement,
)
from eru.translation.english_to_cbit import translate_sentence


_PAGE = r"""<!doctype html>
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
    @media(max-width:900px){.layout{grid-template-columns:1fr}header{padding:18px 22px}}@media(max-width:560px){main{padding:14px}.grid2{grid-template-columns:1fr}.card{padding:14px}header{align-items:flex-start;flex-direction:column}}
  </style>
</head>
<body>
<header><div><h1>Erudite</h1><p>A place to explore word meanings, browse ideas, and decide what to save.</p></div><div class="top-actions"><div class="mode-switch" role="group" aria-label="Choose page detail"><button type="button" id="simple-mode-button" aria-pressed="true">Simple view</button><button type="button" id="advanced-mode-button" aria-pressed="false">More tools</button></div><a class="button secondary" href="/guide">Help and examples</a><span class="badge">PRIVATE · THIS COMPUTER</span></div></header>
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
      <article class="card advanced-only">
        <h2>Observe or assert a CBit</h2><p class="sub">Observation keeps structure without evidence. Assertion records supporting evidence from a named source.</p>
        <form id="cbit-form">
          <div class="grid2"><div class="field"><label>Subject</label><input name="subject" required placeholder="ALICE"></div><div class="field"><label>Predicate</label><input name="predicate" required placeholder="GLORP"></div></div>
          <div class="grid2"><div class="field"><label>Object</label><input name="object" required placeholder="BOOK_SPECIFIC"></div><div class="field"><label>Context (optional)</label><input name="context" placeholder="story-17"></div></div>
          <div class="grid2"><div class="field"><label>Extra role (optional)</label><input name="extra_role" placeholder="PARTNER"></div><div class="field"><label>Extra value (optional)</label><input name="extra_value" placeholder="CAROL"></div></div>
          <div class="field"><label>Modifier (optional)</label><input name="modifier" placeholder="PAST"></div>
          <div class="grid2"><div class="field"><label>Frequency (optional)</label><select name="frequency"><option value="">Not specified</option><option>SOMETIMES</option><option>OCCASIONALLY</option><option>RARELY</option><option>OFTEN</option><option>FREQUENTLY</option><option>USUALLY</option><option>ALWAYS</option><option>NEVER</option></select></div><div class="field"><label>Prevalence (optional)</label><select name="prevalence"><option value="">Not specified</option><option>MOSTLY</option><option>MAINLY</option><option>PREDOMINANTLY</option></select></div></div>
          <div class="grid2"><div class="field"><label>Typed data kind (optional)</label><input name="data_kind" placeholder="NUMBER, EQUATION, POINT, MATRIX"></div><div class="field"><label>Typed data value</label><textarea name="data_value" rows="2" placeholder='42, 2 * 2 = 4, or JSON such as {"frame":"MAP","coordinates":[3,4],"unit":"M"}'></textarea></div></div>
          <p class="hint">Frequency (such as SOMETIMES) describes how often an event occurs; prevalence (such as MOSTLY) describes a majority within the relevant group. They are separate from tense and do not imply exact percentages.</p>
          <label class="check"><input type="checkbox" name="asserted"> Add as a supported assertion</label>
          <div id="assertion-fields" class="grid2" hidden><div class="field"><label>Evidence source</label><input name="source" placeholder="experiment:sample-1"></div><div class="field"><label>Evidence confidence</label><input name="confidence" type="number" min="0" max="1" step="0.05" value="1"></div></div>
          <div class="actions"><button type="submit">Store CBit</button></div>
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
$('#cbit-form [name=asserted]').addEventListener('change',e=>$('#assertion-fields').hidden=!e.target.checked);
$('#cbit-form').addEventListener('submit',async e=>{e.preventDefault();const f=e.currentTarget;const v=values(f);const asserted=f.elements.asserted.checked;const payload={subject:v.subject,predicate:v.predicate,object:v.object,context:v.context||null,extra_role:v.extra_role||null,extra_value:v.extra_value||null,modifier:v.modifier||null,frequency:v.frequency||null,prevalence:v.prevalence||null,data_kind:v.data_kind||null,data_value:v.data_value||null};try{const result=await request(asserted?'/api/assert-cbit':'/api/observe',{...payload,source:v.source||'developer-workbench',confidence:Number(v.confidence||1)});showResult(asserted?'Assertion recorded':'Structure observed',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#text-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/assert-text',values(e.currentTarget));showResult('Text promotion result',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#rule-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/register-category-rule',values(e.currentTarget));showResult('Rule registered',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#infer-button').onclick=async()=>{try{const result=await request('/api/infer',{max_inferences:Number($('#budget').value||1000)});showResult(result.converged?'Inference converged':'Inference stopped: '+result.stopped_reason,result);await refresh()}catch(err){showNotice(err.message,true)}};
$('#inspect-button').onclick=async()=>{try{const result=await request('/api/inspect',{id:$('#inspect-id').value.trim()});showResult('Proposition inspection and explanation',result)}catch(err){showNotice(err.message,true)}};
$('#compare-button').onclick=async()=>{try{const result=await request('/api/compare',{left_id:$('#compare-a').value.trim(),right_id:$('#compare-b').value.trim()});showResult('CBit comparison',result)}catch(err){showNotice(err.message,true)}};
$('#hypothesis-form').addEventListener('submit',async e=>{e.preventDefault();try{const result=await request('/api/hypothesize',values(e.currentTarget));showResult('Hypothesis candidate created',result);await refresh()}catch(err){showNotice(err.message,true)}});
$('#restore-button').onclick=async()=>{try{const payload=JSON.parse($('#snapshot-input').value);const result=await request('/api/restore',payload);showResult('Snapshot restored',result);await refresh()}catch(err){showNotice(err.message,true)}};
$('#reset-button').onclick=async()=>{if(!confirm('Replace the autosaved local workspace with a new empty workspace? Download a snapshot first if you need the current data.'))return;try{const result=await request('/api/reset',{});showResult('Saved workspace reset',result);await refresh()}catch(err){showNotice(err.message,true)}};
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


def _type_name(annotation: Any) -> str:
    if annotation is inspect.Parameter.empty:
        return "Any"
    if annotation is Any:
        return "Any"
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return " | ".join(item.value for item in annotation)
    if is_dataclass(annotation):
        return f"{annotation.__name__} object"
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        return " | ".join(_type_name(item) for item in arguments)
    if origin is not None:
        name = getattr(origin, "__name__", str(origin))
        if arguments:
            return f"{name}[{', '.join(_type_name(item) for item in arguments)}]"
        return name
    return getattr(annotation, "__name__", str(annotation))


def _json_template(annotation: Any) -> Any:
    if annotation is Any or annotation is object or annotation is inspect.Parameter.empty:
        return None
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return next(iter(annotation)).value
    if is_dataclass(annotation):
        hints = get_type_hints(annotation)
        return {
            item.name: _json_template(hints.get(item.name, item.type))
            for item in fields(annotation)
            if item.default is MISSING and item.default_factory is MISSING
        }
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        choices = [item for item in arguments if item is not type(None)]
        return None if len(choices) != len(arguments) else _json_template(choices[0])
    if origin in (tuple, list, set, frozenset, collections.abc.Iterable):
        return []
    if origin in (dict, collections.abc.Mapping):
        return {}
    if annotation is str:
        return ""
    if annotation is bool:
        return False
    if annotation in (int, float, Decimal):
        return 0
    if isinstance(annotation, type) and issubclass(annotation, str):
        return ""
    return None


def _decode_tool_value(value: Any, annotation: Any) -> Any:
    if annotation is Any or annotation is object or annotation is inspect.Parameter.empty:
        return value
    if value is None:
        if annotation is type(None) or type(None) in get_args(annotation):
            return None
        raise TypeError(f"expected {_type_name(annotation)}, got null")
    if isinstance(annotation, type) and issubclass(annotation, Enum):
        return annotation(value)
    if is_dataclass(annotation):
        if not isinstance(value, dict):
            raise TypeError(f"expected an object for {_type_name(annotation)}")
        known_fields = {item.name for item in fields(annotation)}
        unknown = set(value) - known_fields
        if unknown:
            raise TypeError(f"unknown {_type_name(annotation)} field(s): {', '.join(sorted(unknown))}")
        hints = get_type_hints(annotation)
        return annotation(**{
            key: _decode_tool_value(item, hints.get(key, Any))
            for key, item in value.items()
        })
    origin = get_origin(annotation)
    arguments = get_args(annotation)
    if origin in (Union, UnionType):
        failures = []
        for choice in arguments:
            if choice is type(None):
                continue
            try:
                return _decode_tool_value(value, choice)
            except (TypeError, ValueError, KeyError) as error:
                failures.append(str(error))
        raise TypeError(f"value does not match {_type_name(annotation)}: {'; '.join(failures)}")
    if origin is tuple:
        if not isinstance(value, (tuple, list)):
            raise TypeError(f"expected an array for {_type_name(annotation)}")
        if len(arguments) == 2 and arguments[1] is Ellipsis:
            return tuple(_decode_tool_value(item, arguments[0]) for item in value)
        if arguments and len(arguments) != len(value):
            raise TypeError(f"expected {len(arguments)} values for {_type_name(annotation)}")
        return tuple(
            _decode_tool_value(item, arguments[index] if arguments else Any)
            for index, item in enumerate(value)
        )
    if origin in (list, set, frozenset, collections.abc.Iterable, collections.abc.Sequence):
        if not isinstance(value, (tuple, list)):
            raise TypeError(f"expected an array for {_type_name(annotation)}")
        item_type = arguments[0] if arguments else Any
        decoded = [_decode_tool_value(item, item_type) for item in value]
        if origin is set:
            return set(decoded)
        if origin is frozenset:
            return frozenset(decoded)
        return decoded if origin is list else tuple(decoded)
    if origin in (dict, collections.abc.Mapping):
        if not isinstance(value, dict):
            raise TypeError(f"expected an object for {_type_name(annotation)}")
        key_type, item_type = arguments or (Any, Any)
        return {
            _decode_tool_value(key, key_type): _decode_tool_value(item, item_type)
            for key, item in value.items()
        }
    if annotation is bool:
        if not isinstance(value, bool):
            raise TypeError("expected a boolean")
        return value
    if annotation is str:
        if not isinstance(value, str):
            raise TypeError("expected a string")
        return value
    if annotation is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("expected an integer")
        return value
    if annotation is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("expected a number")
        return float(value)
    if annotation is Decimal:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise TypeError("expected a decimal number")
        return Decimal(str(value))
    if isinstance(annotation, type) and issubclass(annotation, str):
        if not isinstance(value, str):
            raise TypeError(f"expected a string for {_type_name(annotation)}")
        return annotation(value)
    return value


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {key: _json_value(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _split_counterfactual_replacement(text: str) -> tuple[str, str]:
    delimiter = " INSTEAD OF "
    depth = 0
    quote: str | None = None
    escaped = False
    for index, character in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
            continue
        if character == "(":
            depth += 1
            continue
        if character == ")":
            depth -= 1
            continue
        if depth == 0 and text[index:index + len(delimiter)].upper() == delimiter:
            replacement = text[:index].strip()
            original = text[index + len(delimiter):].strip()
            if replacement and original:
                return replacement, original
            break
    raise ValueError(
        "use WHAT IF <replacement CBIT> INSTEAD OF <supported CBIT>"
    )


def _is_read_only_reasoning_command(path: str, payload: dict[str, Any]) -> bool:
    if path != "/api/cbit/talk":
        return False
    cbit = payload.get("cbit")
    if not isinstance(cbit, str):
        return False
    command = cbit.strip().upper()
    return (
        command.startswith("WHAT IF ")
        or command.startswith("TRACE ")
        or command == "CHECK TIME"
        or command.startswith("CHECK TIME ")
    )


class DeveloperWorkbench:
    """Request-level actions for the local development workbench."""

    def __init__(
        self,
        interface: DeveloperInterface | None = None,
        *,
        lexical_database: str | None = None,
        native_dataset: str | None = None,
        workspace_path: str | Path | None = None,
        conceptnet_database: str | None = None,
    ) -> None:
        self.lexical_database = lexical_database or str(DEFAULT_DATABASE)
        self.conceptnet_database = conceptnet_database or str(DEFAULT_CONCEPTNET_DATABASE)
        self.native_dataset = native_dataset or str(
            Path(__file__).resolve().parents[2] / DEFAULT_OUTPUT
        )
        self.workspace_path = (
            None if workspace_path is None else Path(workspace_path).expanduser()
        )
        self.interface = interface or self._load_or_create_interface()
        self._native_base: DeveloperInterface | None = None
        self._native_cbits: tuple[Any, ...] = ()
        self._native_index: NativeCBitIndex | None = None
        self._native_cbits_by_component: dict[str, list[Any]] = {}
        self._native_hypernyms: dict[str, list[Any]] = {}
        self.lock = threading.RLock()
        self.interface.set_checkpoint_callback(self.persist)

    def _load_or_create_interface(self) -> DeveloperInterface:
        if self.workspace_path is not None and self.workspace_path.is_file():
            lexical_base = None
            if Path(self.lexical_database).is_file():
                lexical_base = OpenEnglishWordNet(self.lexical_database)
            return DeveloperInterface.load(
                str(self.workspace_path), lexical_base=lexical_base
            )
        return self._new_interface()

    def persist(self) -> None:
        with self.lock:
            if self.workspace_path is not None:
                self.interface.save(str(self.workspace_path))

    def tool_catalog(self) -> list[dict[str, Any]]:
        catalog = []
        for name in sorted(_TOOL_METHODS):
            method = getattr(self.interface, name)
            signature = inspect.signature(method)
            hints = get_type_hints(method)
            parameters = []
            arguments_template: dict[str, Any] = {}
            for parameter in signature.parameters.values():
                annotation = hints.get(parameter.name, parameter.annotation)
                required = parameter.default is inspect.Parameter.empty
                parameters.append({
                    "name": parameter.name,
                    "type": _type_name(annotation),
                    "required": required,
                })
                if required:
                    arguments_template[parameter.name] = _json_template(annotation)
            catalog.append({
                "name": name,
                "description": inspect.getdoc(method) or "",
                "parameters": parameters,
                "arguments_template": arguments_template,
            })
        return catalog

    def invoke_tool(self, payload: dict[str, Any]) -> Any:
        name = payload.get("operation")
        if not isinstance(name, str) or name not in _TOOL_METHODS:
            raise ValueError("unknown or unavailable reasoning operation")
        arguments = payload.get("arguments", {})
        if not isinstance(arguments, dict):
            raise TypeError("operation arguments must be a JSON object")
        method = getattr(self.interface, name)
        signature = inspect.signature(method)
        hints = get_type_hints(method)
        unknown = set(arguments) - set(signature.parameters)
        if unknown:
            raise TypeError(f"unknown argument(s): {', '.join(sorted(unknown))}")
        decoded = {
            key: _decode_tool_value(value, hints.get(
                key, signature.parameters[key].annotation
            ))
            for key, value in arguments.items()
        }
        return method(**decoded)

    def _ensure_native_base(self) -> DeveloperInterface:
        if self._native_base is not None:
            return self._native_base
        if not Path(self.native_dataset).is_file():
            raise FileNotFoundError(f"native CBit dataset not found: {self.native_dataset}")
        base = DeveloperInterface()
        counts = base.load_native_knowledge(self.native_dataset)
        self._native_base = base
        self._native_counts = counts
        core = base.workspace.reasoner.core
        self._native_cbits = core.cbits()
        self._native_index = NativeCBitIndex(core, self._native_cbits)
        for cbit in self._native_cbits:
            proposition = cbit.proposition
            subject = str(proposition.subject)
            for argument in proposition.arguments:
                self._native_cbits_by_component.setdefault(
                    str(argument.referent), []
                ).append(cbit)
            if (
                proposition.predicate == "IS_A"
                and proposition.polarity is Polarity.POSITIVE
                and proposition.scope is Scope.KIND
                and proposition.quantification is Quantification.EVERY
            ):
                self._native_hypernyms.setdefault(subject, []).append(cbit)
        return base

    @staticmethod
    def _argument_label(core: Any, referent: Any) -> str:
        resolved = core.resolve_referent(referent)
        return getattr(resolved, "label", None) or str(referent)

    def _native_lexical_senses(
        self, core: Any, term: str, *, part_of_speech: str = "n"
    ) -> list[dict[str, Any]]:
        assert self._native_index is not None
        return [
            {"concept": item.sense, "lexical_concept": item.lexical_concept,
             "cbit": item.cbit}
            for item in self._native_index.lookup(
                term, part_of_speech=part_of_speech
            )
        ]

    def _native_category_check(self, term: str, category: str) -> dict[str, Any]:
        if not term.strip() or not category.strip():
            raise ValueError("word and category must not be empty")
        base = self._ensure_native_base()
        core = base.workspace.reasoner.core
        sources = self._native_lexical_senses(core, term)
        targets = self._native_lexical_senses(core, category)
        return self._native_check_senses(
            core, sources, targets, {"word": term.strip(), "category": category.strip()}
        )

    def _native_check_senses(
        self, core: Any, sources: list[dict[str, Any]],
        targets: list[dict[str, Any]], question: dict[str, str],
        *, noun_taxonomy: bool = True,
    ) -> dict[str, Any]:
        target_ids = {str(item["concept"].id) for item in targets}
        target_labels = [item["concept"].label for item in targets]
        paths = []
        for source in sources:
            start = str(source["concept"].id)
            queue: list[tuple[str, list[Any]]] = [(start, [])]
            visited = {start}
            found = None
            cursor = 0
            while cursor < len(queue):
                current, path = queue[cursor]
                cursor += 1
                if current in target_ids:
                    found = path
                    break
                for edge in self._native_hypernyms.get(current, ()):
                    next_id = str(edge.proposition.object)
                    if next_id not in visited:
                        visited.add(next_id)
                        queue.append((next_id, [*path, edge]))
            if found is not None:
                paths.append({
                    "word_sense": source["concept"].label,
                    "sense_link": (
                        None if source.get("cbit") is None else {
                            "predicate": source["cbit"].proposition.predicate,
                            "cbit_id": str(source["cbit"].id),
                        }
                    ),
                    "category_path": [
                        {
                            "predicate": edge.proposition.predicate,
                            "subject": self._argument_label(core, edge.proposition.subject),
                            "object": self._argument_label(core, edge.proposition.object),
                            "cbit_id": str(edge.id),
                            "evidence": [
                                {"source": item.source, "stance": item.stance.value,
                                 "content": item.content}
                                for item in core.evidence_for(edge.id)
                            ],
                        }
                        for edge in found
                    ],
                    "matched_category_sense": (
                        self._argument_label(core, found[-1].proposition.object)
                        if found else source["concept"].label
                    ),
                })
        if paths:
            result = "SUPPORTED_BY_TAXONOMY"
        elif sources and targets:
            result = "NOT_FOUND_IN_TAXONOMY"
        else:
            result = (
                "TERM_OR_CATEGORY_NOT_IN_NOUN_BASE"
                if noun_taxonomy else "SENSE_NOT_IN_BASE"
            )
        return {
            "question": question,
            "result": result,
            "source_senses": [item["concept"].label for item in sources],
            "category_senses": target_labels,
            "supporting_paths": paths,
            "dataset_counts": self._native_counts,
            "meaning": (
                "SUPPORTED_BY_TAXONOMY means at least one selected source sense has an "
                "IS_A path to the category. NOT_FOUND_IN_TAXONOMY is not proof of negation."
            ),
            "method": "Followed source HAS_SENSE links and positive IS_A KIND/EVERY CBits; each displayed edge is a stored CBit.",
        }

    def _native_sense_options(self, term: str) -> dict[str, Any]:
        base = self._ensure_native_base()
        assert self._native_index is not None
        exact = self._native_index.lookup(term)
        terms = (normalize_lexical_form(term),) if exact else self._native_index.suggest(term)
        entries = exact or tuple(
            entry
            for suggested_term in terms
            for entry in self._native_index.lookup(suggested_term)
        )[:40]
        return {
            "term": term.strip(),
            "match_type": "exact" if exact else ("prefix" if entries else "none"),
            "suggested_terms": [] if exact else list(terms),
            "senses": [
                {"id": str(item.sense.id),
                 "label": item.sense.label,
                 "description": item.sense.description,
                 "lexical_form": item.lexical_form,
                 "part_of_speech": item.part_of_speech}
                for item in entries
            ],
            "dataset_counts": self._native_counts,
        }

    def _native_ask_cbit(
        self, subject_id: str, predicate: str, object_id: str
    ) -> dict[str, Any]:
        if not subject_id or not object_id or not predicate.strip():
            raise ValueError("choose a database sense for both words and enter a predicate")
        base = self._ensure_native_base()
        core = base.workspace.reasoner.core
        try:
            subject = core.resolve_referent(subject_id)
            obj = core.resolve_referent(object_id)
        except KeyError as error:
            raise ValueError("the selected sense is not in the native CBit database") from error
        if not hasattr(subject, "label") or not hasattr(obj, "label"):
            raise ValueError("CBit query selections must be lexical concepts")
        if predicate.strip().upper() == "IS_A":
            result = self._native_check_senses(
                core,
                [{"concept": subject, "cbit": None}],
                [{"concept": obj, "cbit": None}],
                {"subject": subject.label, "predicate": "IS_A", "object": obj.label},
                noun_taxonomy=False,
            )
            result["query_type"] = "category taxonomy path"
            return result
        direct = [
            cbit for cbit in self._native_cbits
            if cbit.proposition.predicate.casefold() == predicate.strip().casefold()
            and str(cbit.proposition.subject) == subject_id
            and str(cbit.proposition.object) == object_id
        ]
        return {
            "question": {"subject": subject.label, "predicate": predicate.strip(),
                         "object": obj.label},
            "result": "SUPPORTED_BY_STORED_CBIT" if direct else "NOT_FOUND_AS_DIRECT_CBIT",
            "matching_cbits": [
                {"id": str(cbit.id), "predicate": cbit.proposition.predicate,
                 "scope": cbit.proposition.scope.value,
                 "quantification": cbit.proposition.quantification.value,
                 "context": cbit.proposition.context,
                 "evidence": [
                     {"source": item.source, "stance": item.stance.value,
                      "content": item.content}
                     for item in core.evidence_for(cbit.id)
                 ]}
                for cbit in direct
            ],
            "meaning": "Only exact stored CBits are checked for predicates without a declared query rule.",
        }

    def _import_native_cbit(self, cbit_id: str) -> dict[str, Any]:
        if not cbit_id.strip():
            raise ValueError("native CBit ID must not be empty")
        base = self._ensure_native_base()
        source_core = base.workspace.reasoner.core
        target_reasoner = self.interface.workspace.reasoner
        target_core = target_reasoner.core
        source_cbit = source_core.get_cbit(PropositionId(cbit_id))
        if source_cbit is None:
            raise ValueError("CBit ID is not present in the native WordNet dataset")
        source_evidence = source_core.evidence_for(source_cbit.id)
        if not source_evidence:
            raise ValueError("native WordNet CBit has no source evidence to import")

        arguments = []
        for argument in source_cbit.proposition.arguments:
            source_concept = source_core.resolve_referent(argument.referent)
            label = getattr(source_concept, "label", None)
            if not isinstance(label, str) or not label.strip():
                raise ValueError("native CBit contains a non-labeled lexical referent")
            target_concept = target_reasoner.entity(label)
            description = getattr(source_concept, "description", None)
            if description and not target_concept.description:
                target_core.update_concept(
                    target_concept.id, description=description
                )
            arguments.append(Argument(argument.role, target_concept.id))

        proposition = target_core.create_proposition(
            source_cbit.predicate,
            tuple(arguments),
            polarity=source_cbit.proposition.polarity,
            scope=source_cbit.proposition.scope,
            quantification=source_cbit.proposition.quantification,
            context=source_cbit.proposition.context,
        )
        imported_cbit = target_core.get_cbit(proposition.id)
        if imported_cbit is None:
            raise ValueError("source record is not a valid CBit shape")

        existing_evidence = {
            (item.proposition_id, item.stance, item.source, item.content, item.origin)
            for item in target_core.evidences()
        }
        added_evidence = 0
        for item in source_evidence:
            content = f"Imported from OEWN CBit {source_cbit.id}: {item.content or ''}".strip()
            signature = (
                proposition.id,
                item.stance,
                item.source,
                content,
                EvidenceOrigin.DOCUMENT,
            )
            if signature in existing_evidence:
                continue
            self.interface.add_evidence(
                proposition.id,
                item.stance,
                item.source,
                item.confidence,
                origin=EvidenceOrigin.DOCUMENT,
                content=content,
            )
            existing_evidence.add(signature)
            added_evidence += 1
        return {
            "cbit_id": str(imported_cbit.id),
            "predicate": imported_cbit.predicate,
            "context": imported_cbit.proposition.context,
            "evidence_added": added_evidence,
            "assessment": target_core.assessment_for(imported_cbit.id).value,
            "source": "Open English WordNet 2025",
            "note": "Imported only the selected CBit. It remains source-attributed evidence, not an independently verified world fact.",
        }

    def _search_conceptnet(
        self, term: str, *, relation: str | None, limit: int
    ) -> dict[str, Any]:
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertions = resource.lookup(term, limit=limit, relation=relation)
        return {
            "input": {"term": term, "relation": relation, "limit": limit},
            "dataset": resource.metadata(),
            "result_count": len(assertions),
            "all_direct_assertions": resource.count_for_term(term),
            "assertions": assertions,
            "note": (
                "ConceptNet assertions are sourced claims with heterogeneous origins. "
                "Weights are retained as source metadata and are not calibrated truth probabilities."
            ),
        }

    def _knowledge_status(self) -> dict[str, Any]:
        wordnet: dict[str, Any]
        try:
            metadata = OpenEnglishWordNet(self.lexical_database).metadata()
            wordnet = {
                "ready": True,
                "name": "Open English WordNet",
                "release": metadata.get("source_release", "unknown"),
                "items": int(metadata.get("synset_count", 0)),
            }
        except FileNotFoundError:
            wordnet = {
                "ready": False,
                "name": "Open English WordNet",
                "message": "Dictionary index is not built on this computer.",
            }
        try:
            metadata = ConceptNetEnglish(self.conceptnet_database).metadata()
            conceptnet = {
                "ready": True,
                "name": "ConceptNet",
                "release": "5.7.0",
                "items": int(metadata.get("english_assertion_count", 0)),
            }
        except FileNotFoundError:
            conceptnet = {
                "ready": False,
                "name": "ConceptNet",
                "message": "Everyday knowledge index is not installed on this computer.",
            }
        return {"datasets": [wordnet, conceptnet]}

    def _import_conceptnet_assertion(self, assertion_uri: str) -> dict[str, Any]:
        if not assertion_uri.strip():
            raise ValueError("ConceptNet assertion URI must not be empty")
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertion = resource.get_assertion(assertion_uri)
        if assertion is None:
            raise ValueError("assertion URI is not present in the local ConceptNet index")
        result = self._import_conceptnet_assertions(
            (assertion,), include_records=True
        )
        imported = result.pop("records")[0]
        result.update(imported)
        result["assertion_uri"] = assertion_uri
        return result

    def _import_conceptnet_assertions(
        self, assertions: Any, *, include_records: bool = False
    ) -> dict[str, Any]:
        reasoner = self.interface.workspace.reasoner
        core = reasoner.core
        existing = {
            (item.proposition_id, item.source, item.content, item.origin)
            for item in core.evidences()
        }
        imported_assertions = 0
        added_evidence = 0
        proposition_ids: set[str] = set()
        records = []
        for assertion in assertions:
            subject = reasoner.entity(
                concept_label(assertion["start_uri"], assertion["start_term"])
            )
            obj = reasoner.entity(
                concept_label(assertion["end_uri"], assertion["end_term"])
            )
            proposition = core.create_proposition(
                assertion["predicate"],
                (Argument("SUBJECT", subject.id), Argument("OBJECT", obj.id)),
                polarity=Polarity.POSITIVE,
                scope=Scope.INDIVIDUAL,
                quantification=Quantification.NONE,
                context="CONCEPTNET",
            )
            previous_evidence_count = len(core.evidence_for(proposition.id))
            content = (
                f"ConceptNet assertion {assertion['assertion_uri']}; "
                f"source weight={assertion['weight']}; "
                f"source metadata={json.dumps(assertion['metadata'], ensure_ascii=False, sort_keys=True)}"
            )
            signature = (
                proposition.id,
                "ConceptNet 5.7.0",
                content,
                EvidenceOrigin.DOCUMENT,
            )
            if signature not in existing:
                self.interface.add_evidence(
                    proposition.id,
                    EvidenceStance.SUPPORTS,
                    "ConceptNet 5.7.0",
                    1.0,
                    origin=EvidenceOrigin.DOCUMENT,
                    content=content,
                )
                existing.add(signature)
                added_evidence += 1
            proposition_ids.add(str(proposition.id))
            imported_assertions += 1
            if include_records:
                cbit = core.get_cbit(proposition.id)
                if cbit is None:
                    raise ValueError("ConceptNet assertion could not be represented as a CBit")
                records.append({
                    "cbit_id": str(cbit.id),
                    "subject": subject.label,
                    "predicate": cbit.predicate,
                    "object": obj.label,
                    "source_weight": assertion["weight"],
                    "assessment": core.assessment_for(cbit.id).value,
                    "evidence_added": len(core.evidence_for(proposition.id)) - previous_evidence_count,
                })
        result = {
            "assertions_processed": imported_assertions,
            "propositions_in_workspace": len(proposition_ids),
            "evidence_added": added_evidence,
            "source": "ConceptNet 5.7.0",
            "license": "CC BY-SA 4.0",
            "assessment": "SUPPORTED" if added_evidence else "UNCHANGED",
            "note": "Each imported assertion remains attributed DOCUMENT evidence; source weights are not calibrated probabilities.",
        }
        if include_records:
            result["records"] = records
        return result

    def _import_all_conceptnet_for_term(self, term: str) -> dict[str, Any]:
        if not term.strip():
            raise ValueError("term must not be empty")
        resource = ConceptNetEnglish(self.conceptnet_database)
        assertions = resource.lookup(term, limit=None)
        if not assertions:
            raise ValueError(f"no direct ConceptNet assertions found for {term.strip()!r}")
        result = self._import_conceptnet_assertions(assertions)
        result["term"] = term.strip()
        result["all_direct_assertions"] = len(assertions)
        return result

    def _search_native_base(
        self, term: str, part_of_speech: str | None = None
    ) -> dict[str, Any]:
        if not term.strip():
            raise ValueError("word or phrase must not be empty")
        self._ensure_native_base()
        assert self._native_index is not None
        exact = self._native_index.lookup(term, part_of_speech=part_of_speech)
        terms = (
            (normalize_lexical_form(term),)
            if exact
            else self._native_index.suggest(
                term, part_of_speech=part_of_speech
            )
        )
        entries = exact or tuple(
            entry
            for suggested_term in terms
            for entry in self._native_index.lookup(
                suggested_term, part_of_speech=part_of_speech
            )
        )
        core = self._native_base.workspace.reasoner.core
        results = []
        for entry in entries[:12]:
            concept = entry.sense
            related = []
            for cbit in self._native_cbits_by_component.get(str(concept.id), ())[:8]:
                args = []
                for argument in cbit.proposition.arguments:
                    referent = core.resolve_referent(argument.referent)
                    args.append({
                        "role": argument.role,
                        "label": getattr(referent, "label", None) or str(argument.referent),
                    })
                proposition = cbit.proposition
                related.append({
                    "id": str(proposition.id),
                    "predicate": proposition.predicate,
                    "arguments": args,
                    "polarity": proposition.polarity.value,
                    "scope": proposition.scope.value,
                    "quantification": proposition.quantification.value,
                    "context": proposition.context,
                })
                if len(related) == 8:
                    break
            results.append({
                "concept": concept.label,
                "description": concept.description,
                "lexical_form": entry.lexical_form,
                "cbit_count_shown": len(related),
                "cbits": related,
            })
        return {
            "input": term.strip(),
            "match_type": "exact" if exact else ("prefix" if entries else "none"),
            "suggested_terms": [] if exact else list(terms),
            "dataset": "Eru-native Open English WordNet CBits",
            "part_of_speech": part_of_speech,
            "dataset_counts": self._native_counts,
            "matching_concepts": len(entries),
            "shown_concepts": len(results),
            "results": results,
            "note": "Read-only database lookup; word senses are separate concepts.",
        }

    def _new_interface(self) -> DeveloperInterface:
        lexical_base = None
        if Path(self.lexical_database).is_file():
            lexical_base = OpenEnglishWordNet(self.lexical_database)
        return DeveloperInterface(ReasoningWorkspace(lexical_base=lexical_base))

    def state(self) -> dict[str, Any]:
        with self.lock:
            core = self.interface.workspace.reasoner.core
            propositions = []
            for item in core.propositions():
                def label(referent: str) -> str:
                    resolved = core.resolve_referent(referent)
                    value = getattr(resolved, "label", None) or str(referent)
                    return value.rsplit(" [ConceptNet", 1)[0]

                args = {argument.role: label(str(argument.referent)) for argument in item.arguments}
                statement = f"({args.get('SUBJECT', '?')} {item.predicate} {args.get('OBJECT', '?')})"
                display_statement = (
                    f"{args.get('SUBJECT', '?')} — "
                    f"{item.predicate.replace('_', ' ').lower()} → "
                    f"{args.get('OBJECT', '?')}"
                )
                extra = [f"{role}={value}" for role, value in args.items() if role not in {"SUBJECT", "OBJECT"}]
                if extra:
                    statement = statement[:-1] + " " + " ".join(extra) + ")"
                    display_statement += " · " + " · ".join(extra)
                evidence = core.evidence_for(item.id)
                propositions.append({
                    "id": str(item.id),
                    "statement": statement,
                    "display_statement": display_statement,
                    "context": item.context,
                    "assessment": core.assessment_for(item.id).value,
                    "evidence_count": len(evidence),
                    "evidence_sources": sorted({record.source for record in evidence}),
                })
            return {
                "propositions": propositions,
                "rules": [rule.name for rule in self.interface.rules()],
                "hypotheses": [
                    {
                        "id": item.id,
                        "target_kind": item.target_kind,
                        "target_id": item.target_id,
                        "interpretation": item.interpretation,
                        "status": item.status.value,
                    }
                    for item in self.interface.workspace.hypotheses.all()
                ],
                "persistence": {
                    "enabled": self.workspace_path is not None,
                    "saved": (
                        self.workspace_path is not None
                        and self.workspace_path.is_file()
                    ),
                    "path": (
                        str(self.workspace_path)
                        if self.workspace_path is not None
                        else None
                    ),
                },
            }

    def snapshot(self) -> dict[str, object]:
        with self.lock:
            return self.interface.snapshot()

    def _cbit_text(
        self,
        record: PropositionRecord,
        *,
        interface: DeveloperInterface | None = None,
    ) -> str:
        selected_interface = interface or self.interface
        core = selected_interface.workspace.reasoner.core
        return format_cbit(core, record.proposition)

    def _cbit_dialogue_result(
        self,
        record: PropositionRecord,
        *,
        include_explanation: bool = False,
        interface: DeveloperInterface | None = None,
    ) -> dict[str, Any]:
        selected_interface = interface or self.interface
        balance = selected_interface.workspace.reasoner.core.evidence_balance_for(
            record.proposition.id
        )
        evidence = [
            {
                "stance": item.stance.value,
                "source": item.source,
                "confidence": item.confidence,
            }
            for item in record.evidence
        ]
        result: dict[str, Any] = {
            "cbit": self._cbit_text(record, interface=selected_interface),
            "assessment": record.assessment.value,
            "evidence": evidence,
            "evidence_balance": {
                "supporting": str(balance.direct_support_weight),
                "challenging": str(balance.challenging_weight),
                "derivation": str(balance.derivation_weight),
                "total_supporting": str(balance.supporting_weight),
            },
        }
        if record.proposition.data is not None:
            result["structured_data"] = {
                "kind": record.proposition.data.kind,
                "value": record.proposition.data.value,
                "interpretation": describe_structured_data(record.proposition.data),
            }
        if include_explanation or record.assessment.value == "INFERRED":
            explanation = selected_interface.explain(record.proposition.id)
            result["explanation"] = {
                "steps": explanation.steps,
                "uncertainty": explanation.uncertainty,
            }
        return result

    def _handle_cbit_command(self, text: str) -> dict[str, Any] | None:
        normalized = text.strip()
        what_if_prefix = "WHAT IF NOT"
        if normalized.upper() == what_if_prefix or normalized.upper().startswith(
            what_if_prefix + " "
        ):
            command = what_if_prefix
            argument = normalized[len(what_if_prefix):].strip()
            separator = " "
        elif normalized.upper() == "WHAT IF" or normalized.upper().startswith(
            "WHAT IF "
        ):
            command = "WHAT IF"
            argument = normalized[len("WHAT IF"):].strip()
            separator = " "
        else:
            command, separator, argument = normalized.partition(" ")
            command = command.upper()
        if command not in {
            "HELP", "WHY", "CHALLENGE", "CAUSES", "EFFECTS",
            "TRACE", "CHECK", "RULE", "ACTION", "ABDUCE", "INDUCE", "PLAN", "THINK", "APPROVE",
            "IMAGINE", "WHAT IF", "WHAT IF NOT",
        }:
            return None

        if command == "WHY" and argument:
            _, statement = parse_context_prefix(argument)
            if not statement.startswith("("):
                return None

        if command not in {"WHAT IF", "WHAT IF NOT"}:
            argument = argument.strip() if separator else ""
        if command == "HELP":
            return {
                "cbit": text.strip(),
                "message": (
                    "Send a complete CBIT to report evidence or use one ? slot to query. "
                    "Commands: WHY (CBIT), CHALLENGE (CBIT), CAUSES LABEL, EFFECTS LABEL, "
                    "TRACE CAUSES START TO END, CHECK TIME [context=\"...\"], "
                    "RULE TRANSITIVE PREDICATE, RULE name (condition) => (effect), "
                    "ABDUCE (supported CBIT), INDUCE [PREDICATE], ACTION name "
                    "(precondition) => (effect), PLAN (grounded goal), "
                    "THINK (CBIT question), IMAGINE IF (assumed CBIT), "
                    "WHAT IF NOT (supported CBIT), "
                    "WHAT IF (replacement CBIT) INSTEAD OF (supported CBIT), "
                    "IMAGINE IF (assumed CBIT), "
                    "APPROVE RULE <hypothesis-id>."
                ),
            }
        if not argument and command != "INDUCE":
            raise ValueError(f"{command} needs an argument")

        if command == "IMAGINE":
            premise = argument
            if premise[:3].upper() == "IF ":
                premise = premise[3:].strip()
            result = imagine_from_cbit(
                self.interface,
                premise,
                max_inferences=1_000,
            )
            conclusions = [
                {
                    "cbit": item.cbit,
                    "rule": item.rule,
                    "premise_ids": item.premise_ids,
                }
                for item in result.conclusions[:20]
            ]
            message = (
                "I treated the CBIT as a temporary assumption, then applied the "
                "registered rules in an isolated copy. No inferred conclusion was "
                "added to saved knowledge. "
            )
            if result.inference_run.converged:
                message += "The rule search reached a fixed point."
            else:
                message += (
                    "The 1,000-inference budget was reached; further possibilities "
                    "may remain."
                )
            return {
                "cbit": text.strip(),
                "message": message,
                "scenario": {
                    "id": result.scenario.id,
                    "assumption": result.assumption,
                    "assumptions": result.scenario.assumptions,
                    "possibilities": result.scenario.possibilities,
                    "context": result.scenario.context,
                    "inference_count": len(result.inference_run.inferences),
                    "converged": result.inference_run.converged,
                    "stopped_reason": result.inference_run.stopped_reason,
                    "conclusions": conclusions,
                    "saved_as_fact": False,
                },
                "changed": True,
            }

        if command in {"WHAT IF", "WHAT IF NOT"}:
            replacement_input = None
            if command == "WHAT IF":
                replacement_text, original_text = _split_counterfactual_replacement(
                    argument
                )
                replacement_input = parse_cbit_tuple(replacement_text)
                value = parse_cbit_tuple(original_text)
            else:
                value = parse_cbit_tuple(argument)
            matches = find_matching_cbits(self.interface, value)
            eligible = [
                record
                for record in matches
                if record.proposition.polarity is Polarity.POSITIVE
                and record.assessment.value in {"SUPPORTED", "INFERRED"}
            ]
            if not eligible:
                if not matches:
                    raise ValueError(
                        f"{command} needs an existing exact CBIT; an unknown claim "
                        "cannot be treated as an established fact."
                    )
                assessments = ", ".join(sorted({record.assessment.value for record in matches}))
                raise ValueError(
                    f"{command} needs a currently supported positive CBIT. "
                    f"The matching record(s) are {assessments}; challenges are evidence, "
                    "not an assumption that the claim is false."
                )

            proposition_ids = tuple(record.proposition.id for record in eligible)
            if replacement_input is None:
                comparison = compare_assuming_absent(
                    self.interface,
                    proposition_ids,
                    max_inferences=1_000,
                )
                assumption = "The selected positive proposition(s) are withheld."
                semantics = (
                    "No negative proposition was asserted; direct support is removed "
                    "only in the hypothetical branch."
                )
            else:
                comparison = compare_assuming_replacement(
                    self.interface,
                    proposition_ids,
                    replacement_input,
                    max_inferences=1_000,
                )
                assumption = (
                    f"{replacement_text} is assumed instead of {original_text}."
                )
                semantics = (
                    "Direct support for the original is removed and the replacement "
                    "is assumed only in the hypothetical branch."
                )
            lost = [
                {"cbit": item.cbit, "baseline_assessment": item.assessment.value}
                for item in comparison.lost[:20]
            ]
            gained = [
                {"cbit": item.cbit, "hypothetical_assessment": item.assessment.value}
                for item in comparison.gained[:20]
            ]
            reassessed = [
                {
                    "cbit": item.cbit,
                    "baseline_assessment": item.baseline.value,
                    "hypothetical_assessment": item.hypothetical.value,
                }
                for item in comparison.reassessed[:20]
            ]
            converged = (
                comparison.baseline_converged
                and comparison.hypothetical_converged
            )
            action = (
                f"replaced {len(eligible)} supported positive CBIT(s)"
                if replacement_input is not None
                else f"withheld {len(eligible)} supported positive CBIT(s)"
            )
            message = (
                f"I {action} in an isolated hypothetical branch and reran the registered "
                "rules. This does not change saved knowledge. "
            )
            if converged:
                message += "Both branches reached a fixed point."
            else:
                message += (
                    "At least one branch reached the 1,000-inference budget before a "
                    "fixed point; these differences may be incomplete."
                )
            return {
                "cbit": text.strip(),
                "message": message,
                "counterfactual": {
                    "assumption": assumption,
                    "semantics": semantics,
                    "lost_count": len(comparison.lost),
                    "lost": lost,
                    "gained_count": len(comparison.gained),
                    "gained": gained,
                    "reassessed_count": len(comparison.reassessed),
                    "reassessed": reassessed,
                    "retained_count": comparison.retained_count,
                    "baseline_converged": comparison.baseline_converged,
                    "hypothetical_converged": comparison.hypothetical_converged,
                    "baseline_stop_reason": comparison.baseline_stop_reason,
                    "hypothetical_stop_reason": comparison.hypothetical_stop_reason,
                },
            }

        if command == "WHY":
            inference = self._dialogue_inference()
            value = parse_cbit_tuple(argument)
            records = find_matching_cbits(self.interface, value)
            matches = [
                self._cbit_dialogue_result(record, include_explanation=True)
                for record in records[:20]
            ]
            if not matches:
                message = "I don't have this exact CBIT in this context; that is unknown, not false."
            else:
                conflicts = sum(item["assessment"] == "CONFLICTING" for item in matches)
                message = f"I found {len(records)} matching CBIT(s) and their evidence or derivations."
                if conflicts:
                    message += f" {conflicts} has conflicting support and challenge evidence."
            derived_count = 0 if inference is None else len(inference.inferences)
            if derived_count:
                message += f" Registered rules also saved {derived_count} new derived CBIT(s)."
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": matches,
                "changed": bool(derived_count),
            }

        if command == "CHALLENGE":
            value = parse_cbit_tuple(argument)
            records = find_matching_cbits(self.interface, value)
            if not records:
                raise ValueError(
                    "CHALLENGE needs an existing exact CBIT; first report or observe it"
                )
            for record in records:
                self.interface.add_evidence(
                    record.proposition.id,
                    EvidenceStance.CHALLENGES,
                    "workbench:user-challenge",
                    1.0,
                    origin=EvidenceOrigin.TESTIMONY,
                    content="The user explicitly challenged this CBIT.",
                )
            refreshed = [
                self._cbit_dialogue_result(self.interface.inspect(record.proposition.id))
                for record in records
            ]
            assessments = {item["assessment"] for item in refreshed}
            message = (
                "I recorded your challenge as evidence; I did not erase the earlier evidence."
            )
            if "CONFLICTING" in assessments:
                message += " Supporting and challenging weights are tied, so this CBIT is CONFLICTING."
            elif "SUPPORTED" in assessments:
                message += " Supporting evidence still has greater total confidence than the challenge."
            elif "INFERRED" in assessments:
                message += " The derivation still outweighs the direct challenge."
            else:
                message += " The CBIT is challenged, not established as false."
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": refreshed,
                "changed": True,
            }

        if command in {"CAUSES", "EFFECTS"}:
            context, concept = parse_contextual_label(argument)
            records = find_explicit_causal_links(
                self.interface,
                concept,
                direction="causes" if command == "CAUSES" else "effects",
                context=context,
            )
            matches = [self._cbit_dialogue_result(record) for record in records[:20]]
            if command == "CAUSES":
                message = (
                    f"I found {len(records)} explicitly supported cause link(s) for {concept}."
                    if records
                    else f"I found no explicit supported cause links for {concept} in this context; I did not infer one."
                )
            else:
                message = (
                    f"I found {len(records)} explicitly supported effect link(s) for {concept}."
                    if records
                    else f"I found no explicit supported effect links for {concept} in this context; I did not infer one."
                )
            return {"cbit": text.strip(), "message": message, "matches": matches}

        if command == "TRACE":
            relation, relation_separator, endpoints = argument.partition(" ")
            if not relation_separator or relation.upper() != "CAUSES":
                raise ValueError("usage: TRACE CAUSES START TO END")
            start_text, delimiter, target_text = endpoints.partition(" TO ")
            if not delimiter:
                raise ValueError(
                    "usage: TRACE CAUSES [context=\"...\"] START TO END"
                )
            context, start = parse_contextual_label(start_text)
            target_context, target = parse_contextual_label(target_text)
            if target_context is not None:
                raise ValueError(
                    "put an optional context prefix before START, not before END"
                )
            search = find_explicit_causal_paths(
                self.interface,
                start,
                target,
                context=context,
                max_depth=5,
                max_paths=20,
                max_expansions=10_000,
            )
            paths = [
                {
                    "links": [
                        self._cbit_dialogue_result(record)
                        for record in path
                    ],
                    "chain": [format_cbit(
                        self.interface.workspace.reasoner.core,
                        record.proposition,
                    ) for record in path],
                }
                for path in search.paths
            ]
            message = (
                f"Found {len(paths)} explicitly supported causal path(s) from "
                f"{start} to {target} in this context. Each path is a chain of "
                "separately supported links, not proof of a direct cause."
                if paths
                else (
                    f"Found no explicitly supported causal path from {start} to "
                    f"{target} in this context within {5} links."
                )
            )
            if search.truncated:
                message += " The search reached its path or exploration limit; results may be incomplete."
            return {
                "cbit": text.strip(),
                "message": message,
                "paths": paths,
                "path_count": len(paths),
                "explored_states": search.explored_states,
                "truncated": search.truncated,
                "max_depth": 5,
                "context": context,
            }

        if command == "CHECK":
            check_kind, check_separator, check_argument = argument.partition(" ")
            if not check_separator or check_kind.upper() != "TIME":
                raise ValueError("usage: CHECK TIME [context=\"...\"]")
            context, remainder = parse_context_prefix(check_argument)
            if remainder:
                raise ValueError("usage: CHECK TIME [context=\"...\"]")
            search = find_supported_temporal_cycles(
                self.interface,
                context=context,
                all_contexts=context is None,
                max_depth=20,
                max_cycles=20,
                max_expansions=10_000,
            )
            cycles = [
                {
                    "context": cycle[0].proposition.context,
                    "links": [
                        self._cbit_dialogue_result(record)
                        for record in cycle
                    ],
                    "chain": [
                        format_cbit(
                            self.interface.workspace.reasoner.core,
                            record.proposition,
                        )
                        for record in cycle
                    ],
                }
                for cycle in search.cycles
            ]
            message = (
                f"Found {len(cycles)} supported strict-order cycle(s). Each cycle "
                "shows the exact BEFORE links that cannot all hold in a strict "
                "timeline; I did not alter or reject any saved claim."
                if cycles
                else (
                    "Found no supported strict-order BEFORE cycles "
                    f"{'across contexts' if context is None else f'in context {context!r}'}."
                )
            )
            if search.truncated:
                message += " The search reached a depth, cycle, or exploration limit; results may be incomplete."
            return {
                "cbit": text.strip(),
                "message": message,
                "cycles": cycles,
                "cycle_count": len(cycles),
                "explored_states": search.explored_states,
                "truncated": search.truncated,
                "context": context,
                "all_contexts": context is None,
                "max_depth": 20,
            }

        if command == "RULE":
            rule_kind, rule_separator, rule_body = argument.partition(" ")
            if not rule_separator:
                raise ValueError(
                    "usage: RULE TRANSITIVE <PREDICATE> or RULE <name> (<condition>) => (<effect>)"
                )
            if rule_kind.casefold() == "transitive":
                context, predicate = parse_contextual_label(rule_body)
                if context is not None:
                    raise ValueError("transitivity rules are context-scoped by their CBIT premises, not by declaration")
                rule = transitivity_rule(
                    predicate=predicate,
                    name=f"transitivity: {predicate}",
                    polarity=Polarity.POSITIVE,
                )
            else:
                rule = parse_abduction_rule(self.interface, argument)
            self.interface.register_rule(rule)
            return {
                "cbit": text.strip(),
                "message": (
                    f"Registered explicit rule {rule.name!r}. It is listed in More tools; "
                    "registering the rule enables it for matching CBITs."
                ),
                "changed": True,
            }

        if command == "ACTION":
            action = parse_action_schema(argument)
            self.interface.register_action(action)
            return {
                "cbit": text.strip(),
                "message": (
                    f"Registered hypothetical action {action.name!r}. It is only used to "
                    "search for plans; it will never be executed or assert its effects."
                ),
                "changed": True,
            }

        if command == "THINK":
            pattern = parse_cbit_query_pattern(argument)
            inference = self._dialogue_inference()
            report = deliberate_on_query(self.interface, pattern)
            candidates = [
                {
                    "text": item.rule_text,
                    "hypothesis_id": item.hypothesis_id,
                    "status": item.status,
                    "strategy": item.strategy,
                    "feedback_count": item.feedback_count,
                    "feedback_score": item.feedback_score,
                    "feedback_scope": item.feedback_scope,
                    "detail": (
                        f"Candidate rule {item.rule_name}; status {item.status}; "
                        f"learned from {item.example_count} direct examples; checked "
                        f"{item.tested_subject_count} applicable subjects, with "
                        f"{item.confirmed_case_count} direct confirmations. "
                        + (
                            f"Prior feedback for this {item.feedback_scope} averages "
                            f"{item.feedback_score:+.2f} across {item.feedback_count} "
                            "review(s). "
                            if item.feedback_scope != "none"
                            else ""
                        )
                        + (
                            "Examples: " + "; ".join(item.examples) + ". "
                            if item.examples
                            else ""
                        )
                        + (
                            "Counterexamples/challenges: "
                            + ", ".join(item.counterexamples)
                            + ". "
                            if item.counterexamples
                            else "No explicit counterexample was found in the checked cases. "
                        )
                        + (
                            "Other applicable cases without a known outcome: "
                            + ", ".join(item.open_cases)
                            + ". "
                            if item.open_cases
                            else ""
                        )
                        + (
                            f"{len(item.already_inferred_cases)} case(s) already have "
                            "rule-derived outcomes, which are not independent validation. "
                            if item.already_inferred_cases
                            else ""
                        )
                        + f"Review hypothesis {item.hypothesis_id}. "
                        + (
                            "This rule is already active."
                            if item.status == "CONFIRMED"
                            else "This rule is not active."
                        )
                    ),
                }
                for item in report.candidates
            ]
            predictions = [
                {
                    "text": statement,
                    "hypothesis_id": candidate.hypothesis_id,
                    "strategy": candidate.strategy,
                    "detail": (
                        f"Candidate consequence of rule {candidate.rule_name}; "
                        f"hypothesis {candidate.hypothesis_id}. Not asserted as fact. "
                        "Review truth and reasoning quality separately."
                    ),
                }
                for candidate in report.candidates
                for statement in candidate.predictions
            ]
            active_candidate_count = sum(
                item["status"] == "CONFIRMED" for item in candidates
            )
            message = (
                f"I checked {report.scanned_claim_count} simple CBIT record(s) "
                f"and proposed {len(candidates)} candidate rule(s). "
                "I tested those patterns against available direct evidence. "
            )
            if active_candidate_count:
                message += (
                    f"{active_candidate_count} candidate rule(s) were already approved; "
                    "any new predictions remain provisional."
                )
            else:
                message += (
                    "These rules are not active and predicted conclusions were not asserted."
                )
            if report.truncated:
                message += " The search reached its configured limit, so this is not exhaustive."
            if inference is not None and inference.inferences:
                message += (
                    f" Separately, registered rules saved "
                    f"{len(inference.inferences)} derived CBIT(s)."
                )
            if not candidates:
                message += " No repeated, query-relevant pattern met the minimum example count."
            matches = [
                self._cbit_dialogue_result(record)
                for record in find_matching_cbit_patterns(self.interface, pattern)[:20]
            ]
            return {
                "cbit": text.strip(),
                "message": message,
                "matches": matches,
                "candidates": candidates,
                "predictions": predictions,
                "changed": bool(candidates) or bool(inference and inference.inferences),
            }

        if command == "APPROVE":
            approval_kind, approval_separator, hypothesis_id = argument.partition(" ")
            if (
                not approval_separator
                or approval_kind.casefold() != "rule"
                or not hypothesis_id.strip()
            ):
                raise ValueError("usage: APPROVE RULE <hypothesis-id>")
            hypothesis = self.interface.workspace.hypotheses.get(hypothesis_id.strip())
            counterexample_count = sum(
                item.stance == "CHALLENGES" for item in hypothesis.evidence
            )
            rule = self.interface.approve_candidate_rule(hypothesis_id.strip())
            inference = self._dialogue_inference()
            derived = []
            if inference is not None:
                derived = [
                    self._cbit_dialogue_result(self.interface.inspect(item.conclusion.id))
                    for item in inference.inferences[:20]
                ]
            message = (
                f"Approved and activated candidate rule {rule.name!r}. "
                f"Hypothesis {hypothesis_id.strip()} is CONFIRMED for use; this "
                "does not establish the rule as universally true."
            )
            if counterexample_count:
                message += (
                    f" Note: it had {counterexample_count} challenging evidence item(s); "
                    "those remain visible and may make derived conclusions conflicting."
                )
            if derived:
                message += f" The rule produced {len(inference.inferences)} derived CBIT(s)."
            else:
                message += " No new conclusion followed from the current facts."
            return {
                "cbit": text.strip(),
                "message": message,
                "derived": derived,
                "changed": True,
            }

        if command == "ABDUCE":
            candidates = abduce_for_cbit(self.interface, argument)
            rendered = [
                {
                    "text": f"Candidate explanation under {candidate.rule_name!r}",
                    "detail": (
                        f"Conditions: {' AND '.join(candidate.conditions)}. "
                        f"Missing: {' AND '.join(candidate.missing_conditions)}. "
                        f"Status: {candidate.hypothesis.status.value}; hypothesis ID: "
                        f"{candidate.hypothesis.id}. Candidate only; no condition or "
                        "new proposition was asserted."
                    ),
                }
                for _, candidate in candidates[:20]
            ]
            message = (
                f"I found {len(candidates)} candidate explanation(s). They are hypotheses, not facts."
                if candidates
                else "No candidate explanation was generated from the registered rules."
            )
            return {
                "cbit": text.strip(),
                "message": message,
                "candidates": rendered,
                "changed": bool(candidates),
            }

        if command == "INDUCE":
            context, predicate = (None, None)
            if argument:
                context, predicate = parse_contextual_label(argument)
            candidates = self.interface.induce_patterns(predicate=predicate)
            if context is not None:
                candidates = tuple(
                    candidate for candidate in candidates
                    if candidate.hypothesis.context == context
                )
            rendered = [
                {
                    "text": candidate.pattern,
                    "detail": (
                        f"{candidate.example_count} examples; varying role "
                        f"{candidate.varying_role}; status "
                        f"{candidate.hypothesis.status.value}; hypothesis ID "
                        f"{candidate.hypothesis.id}. Candidate pattern only; it is "
                        "not an installed rule or established fact."
                    ),
                }
                for candidate in candidates[:20]
            ]
            message = (
                f"I found {len(candidates)} recurring pattern candidate(s)."
                if candidates
                else "I found no recurring supported pattern meeting the minimum example count."
            )
            return {
                "cbit": text.strip(),
                "message": message,
                "candidates": rendered,
                "changed": bool(candidates),
            }

        if command == "PLAN":
            goals, context = parse_goals(argument)
            result = self.interface.plan_all(goals, context=context)
            if not result.found:
                detail = (
                    f"No plan found. Search stopped because: {result.stop_reason or 'no registered action sequence reached the goal'}. "
                    "Planning did not change stored facts."
                )
                message = "I couldn't find a plan using only the registered hypothetical actions and supported facts."
            else:
                steps = [
                    f"{index}. {step.action} "
                    f"({', '.join(f'{name}={value}' for name, value in step.bindings)})"
                    for index, step in enumerate(result.steps, start=1)
                ]
                cost = (
                    "unknown"
                    if result.total_cost is None
                    else f"{result.total_cost:g}"
                )
                detail = (
                    f"Plan steps: {'; '.join(steps)}. Estimated cost: "
                    f"{cost}. This is hypothetical; it was not executed "
                    "and no effects were asserted."
                )
                message = "I found a hypothetical plan using registered actions and supported facts."
            return {
                "cbit": text.strip(),
                "message": message,
                "plans": [{"text": result.goal, "detail": detail}],
            }

        raise AssertionError(f"unhandled CBIT command: {command}")

    def _dialogue_inference(self) -> InferenceRun | None:
        if not self.interface.rules():
            return None
        return self.interface.infer(max_inferences=1_000)

    def _dialogue_referents(self, record: PropositionRecord) -> set[str]:
        core = self.interface.workspace.reasoner.core
        return {
            str(
                getattr(core.resolve_referent(argument.referent), "label", None)
                or argument.referent
            ).casefold()
            for argument in record.proposition.arguments
            if argument.role in {"SUBJECT", "OBJECT"}
        }

    def handle(self, path: str, payload: dict[str, Any]) -> tuple[int, Any]:
        with self.lock:
            if path == "/api/state":
                return 200, self.state()
            if path == "/api/translation/english-to-cbit":
                sentence = payload.get("sentence")
                if not isinstance(sentence, str) or not sentence.strip():
                    raise ValueError("enter an English sentence")
                advanced = payload.get("advanced", False)
                if not isinstance(advanced, bool):
                    raise TypeError("advanced must be a boolean")
                try:
                    result = translate_sentence(sentence.strip(), include_debug=advanced)
                except (FileNotFoundError, RuntimeError) as error:
                    return 503, {"error": str(error)}
                return 200, result
            if path == "/api/tools/invoke":
                return 200, self.invoke_tool(payload)
            if path == "/api/cbit/feedback":
                kind = payload.get("kind")
                direction = payload.get("direction")
                statement = payload.get("statement")
                rationale = payload.get("rationale")
                strength = payload.get("strength")
                if kind not in {"conclusion", "reasoning"}:
                    raise ValueError("feedback kind must be conclusion or reasoning")
                if direction not in {"positive", "negative"}:
                    raise ValueError("feedback direction must be positive or negative")
                if not isinstance(statement, str):
                    raise TypeError("feedback statement must be a string")
                if not isinstance(rationale, str) or not rationale.strip():
                    raise ValueError("explain why this conclusion or reasoning was good or bad")
                strengths = {"light": 0.25, "medium": 0.6, "strong": 1.0}
                if strength not in strengths:
                    raise ValueError("feedback strength must be light, medium, or strong")

                value = parse_cbit_tuple(statement)
                if (
                    value.extra_role is not None
                    or value.extra_value is not None
                    or value.extra_proposition is not None
                    or value.modifier is not None
                ):
                    raise ValueError("feedback currently applies to simple triple conclusions")
                confidence = strengths[strength]
                if kind == "conclusion":
                    cbit = self.interface.observe(value).cbit
                    evidence = self.interface.add_evidence(
                        cbit.id,
                        EvidenceStance.SUPPORTS
                        if direction == "positive"
                        else EvidenceStance.CHALLENGES,
                        "workbench:human-reasoning-review",
                        confidence,
                        origin=EvidenceOrigin.HUMAN_REVIEW,
                        content=rationale.strip(),
                    )
                    record = self.interface.inspect(cbit.id)
                    balance = self.interface.workspace.reasoner.core.evidence_balance_for(
                        cbit.id
                    )
                    return 200, {
                        "message": (
                            f"Recorded {direction} conclusion feedback at {strength} "
                            f"strength. Support totals {balance.supporting_weight}; "
                            f"challenges total {balance.challenging_weight}. The CBIT "
                            f"is {record.assessment.value}."
                        ),
                        "kind": kind,
                        "statement": self._cbit_text(record),
                        "assessment": record.assessment.value,
                        "evidence_id": str(evidence.id),
                        "confidence": evidence.confidence,
                        "evidence_balance": {
                            "supporting": str(balance.direct_support_weight),
                            "challenging": str(balance.challenging_weight),
                            "derivation": str(balance.derivation_weight),
                            "total_supporting": str(balance.supporting_weight),
                        },
                        "rationale": rationale.strip(),
                    }

                hypothesis_id = payload.get("hypothesis_id")
                if not isinstance(hypothesis_id, str) or not hypothesis_id.strip():
                    raise ValueError("reasoning feedback needs its candidate hypothesis ID")
                hypothesis = self.interface.workspace.hypotheses.get(hypothesis_id)
                if hypothesis.target_kind != "INDUCTIVE_RULE":
                    raise ValueError("reasoning feedback must target a learned rule candidate")
                if hypothesis.context != value.context:
                    raise ValueError("reasoning feedback must stay in the candidate's context")
                rule = self.interface.candidate_rule(hypothesis_id)
                conclusion_object = rule.conclusion.object
                if (
                    value.predicate.casefold() != rule.conclusion.predicate.casefold()
                    or not isinstance(conclusion_object, str)
                ):
                    raise ValueError("feedback statement does not match the candidate conclusion")
                resolved_object = self.interface.workspace.reasoner.core.resolve_referent(
                    conclusion_object
                )
                object_label = getattr(resolved_object, "label", None) or str(conclusion_object)
                if object_label.casefold() != value.object.casefold():
                    raise ValueError("feedback statement does not match the candidate conclusion")
                if len(rule.premises) == 1:
                    strategy = "single-premise"
                elif (
                    isinstance(rule.premises[0].object, Variable)
                    and isinstance(rule.premises[1].subject, Variable)
                    and rule.premises[0].object.name == rule.premises[1].subject.name
                ):
                    strategy = "relationship-chain"
                else:
                    strategy = "two-premise"
                if payload.get("strategy") != strategy:
                    raise ValueError("feedback strategy does not match the candidate rule")
                context = value.context or "__unscoped__"
                reward = confidence if direction == "positive" else -confidence
                known_evidence_ids = {
                    str(item.id)
                    for item in self.interface.workspace.reasoner.core.evidences()
                }
                linked_evidence = tuple(
                    item.evidence_id for item in hypothesis.evidence
                    if item.evidence_id in known_evidence_ids
                )
                outcome = self.interface.record_decision_outcome(
                    str(uuid4()),
                    context,
                    f"reasoning-rule:{rule.name}",
                    reward,
                    source="workbench:human-reasoning-review",
                    evidence_ids=linked_evidence,
                    notes=rationale.strip(),
                    strategy=strategy,
                )
                count, score, scope = (
                    self.interface.workspace.adaptation.reasoning_feedback_value(
                        context=context,
                        action=f"reasoning-rule:{rule.name}",
                        strategy=strategy,
                    )
                )
                return 200, {
                    "message": (
                        f"Recorded {direction} feedback about the reasoning approach "
                        f"at {strength} strength. This {scope} feedback now averages "
                        f"{score:+.2f} across {count} review(s); it changes future "
                        "candidate ranking, not the truth of the conclusion."
                    ),
                    "kind": kind,
                    "hypothesis_id": hypothesis_id,
                    "strategy": strategy,
                    "reward": str(outcome.reward),
                    "feedback_count": count,
                    "feedback_score": str(score),
                    "feedback_scope": scope,
                    "rationale": rationale.strip(),
                }
            if path == "/api/cbit/talk":
                text = payload.get("cbit")
                if not isinstance(text, str):
                    raise TypeError("cbit must be a string")
                command_result = self._handle_cbit_command(text)
                if command_result is not None:
                    return 200, command_result
                cbit_question = parse_cbit_question(text)
                if cbit_question is not None:
                    result = answer_cbit_question(self.interface, cbit_question)
                    matches = []
                    for record in result.matches[:20]:
                        item = self._cbit_dialogue_result(
                            record,
                            include_explanation=record.assessment.value == "INFERRED",
                            interface=result.branch,
                        )
                        item.update(
                            {
                                "polarity": record.proposition.polarity.value,
                                "scope": record.proposition.scope.value,
                                "quantification": (
                                    record.proposition.quantification.value
                                ),
                            }
                        )
                        matches.append(item)
                    response_plan = plan_cbit_response(
                        text,
                        status=result.status,
                        answer=result.answer,
                        matches=result.matches,
                        fallback=result.message,
                    )
                    simple_response = realize_simple_english(
                        response_plan,
                        question=text,
                        interface=result.branch,
                    )
                    return 200, {
                        "cbit": text.strip(),
                        "message": result.message,
                        "response": simple_response.response,
                        "reasoning": simple_response.reasoning,
                        "question_status": result.status,
                        "answer": result.answer,
                        "assumptions": result.assumptions,
                        "matches": matches,
                        "match_count": len(result.matches),
                        "changed": False,
                    }
                natural_answer = answer_natural_question(self.interface, text)
                if natural_answer is not None:
                    inference = None
                    if natural_answer.status not in {
                        "UNSUPPORTED",
                        "INSTRUCTION_IGNORED",
                    }:
                        inference = self._dialogue_inference()
                        natural_answer = (
                            answer_natural_question(self.interface, text)
                            or natural_answer
                        )
                    matches = [
                        self._cbit_dialogue_result(
                            record,
                            include_explanation=record.assessment.value == "INFERRED",
                        )
                        for record in natural_answer.matches[:20]
                    ]
                    response_plan = plan_cbit_response(
                        text,
                        status=natural_answer.status,
                        answer=natural_answer.answer,
                        matches=natural_answer.matches,
                        fallback=natural_answer.message,
                    )
                    simple_response = realize_simple_english(
                        response_plan,
                        question=text,
                        interface=self.interface,
                    )
                    message = natural_answer.message
                    derived_count = (
                        0 if inference is None else len(inference.inferences)
                    )
                    if derived_count:
                        message += (
                            f" Registered rules also saved {derived_count} "
                            "new derived CBIT(s)."
                        )
                    return 200, {
                        "cbit": text.strip(),
                        "message": message,
                        "response": simple_response.response,
                        "reasoning": simple_response.reasoning,
                        "question_status": natural_answer.status,
                        "answer": natural_answer.answer,
                        "matches": matches,
                        "match_count": len(natural_answer.matches),
                        "changed": bool(derived_count),
                    }
                try:
                    pattern = parse_cbit_query_pattern(text)
                except ValueError:
                    pattern = None

                if pattern is not None:
                    inference = self._dialogue_inference()
                    records = find_matching_cbit_patterns(self.interface, pattern)
                    matches = [
                        self._cbit_dialogue_result(record)
                        for record in records[:20]
                    ]
                    message = (
                        f"I found {len(records)} matching CBIT(s)."
                        if records
                        else "I couldn't find a matching CBIT in this context. "
                        "That means unknown here, not false."
                    )
                    conflicts = sum(
                        record.assessment.value == "CONFLICTING"
                        for record in records
                    )
                    if conflicts:
                        message += (
                            f" {conflicts} matching CBIT(s) have conflicting evidence; "
                            "I will not choose one side as simply true."
                        )
                    derived_count = 0 if inference is None else len(inference.inferences)
                    response_plan = plan_cbit_response(
                        text,
                        status="ANSWERED" if records else "UNKNOWN",
                        answer=None,
                        matches=records,
                        fallback=message,
                    )
                    simple_response = realize_simple_english(
                        response_plan,
                        question=text,
                        interface=self.interface,
                    )
                    if derived_count:
                        message += (
                            f" Registered rules also saved {derived_count} new derived CBIT(s)."
                        )
                    return 200, {
                        "cbit": text.strip(),
                        "message": message,
                        "response": simple_response.response,
                        "reasoning": simple_response.reasoning,
                        "matches": matches,
                        "match_count": len(records),
                        "changed": bool(derived_count),
                    }

                value = parse_cbit_tuple(text)
                cbit, _ = self.interface.assert_cbit(
                    value,
                    source="workbench:user-reported",
                    confidence=1.0,
                    origin=EvidenceOrigin.TESTIMONY,
                )
                asserted = self.interface.inspect(cbit.id)
                inference = self._dialogue_inference()
                input_labels = {value.subject.casefold(), value.object.casefold()}
                derived_records = []
                derived_ids: set[str] = set()
                if inference is not None:
                    for result in inference.inferences:
                        identifier = str(result.conclusion.id)
                        if identifier in derived_ids or result.conclusion.context != value.context:
                            continue
                        record = self.interface.inspect(identifier)
                        if not self._dialogue_referents(record).intersection(input_labels):
                            continue
                        derived_ids.add(identifier)
                        derived_records.append(self._cbit_dialogue_result(record))

                related_records = []
                for stored_cbit in self.interface.workspace.reasoner.core.cbits():
                    if stored_cbit.id == cbit.id:
                        continue
                    if stored_cbit.proposition.context != value.context:
                        continue
                    record = self.interface.inspect(stored_cbit.id)
                    if not self._dialogue_referents(record).intersection(input_labels):
                        continue
                    if str(record.proposition.id) in derived_ids:
                        continue
                    related_records.append(self._cbit_dialogue_result(record))
                    if len(related_records) == 10:
                        break

                message = (
                    f"I recorded {text.strip()} as your reported evidence. "
                    "This is what you told me, not independent verification."
                )
                if value.data is not None:
                    message += " " + describe_structured_data(value.data)
                if asserted.assessment.value == "CONFLICTING":
                    message += (
                        " The CBIT is CONFLICTING because earlier challenge evidence remains; "
                        "I will not treat the claim as simply true."
                    )
                if derived_records:
                    message += f" I derived {len(derived_records)} related CBIT(s) using registered rules."
                elif inference is None:
                    message += " No reasoning rules are registered, so I couldn't derive anything new."
                else:
                    message += " No new related conclusion followed from the registered rules."
                return 200, {
                    "cbit": text.strip(),
                    "message": message,
                    "matches": (
                        [self._cbit_dialogue_result(asserted)]
                        if asserted.assessment.value == "CONFLICTING"
                        else []
                    ),
                    "changed": True,
                    "derived": derived_records[:20],
                    "related": related_records,
                }
            if path in {"/api/observe", "/api/assert-cbit"}:
                context_value = payload.get("context")
                nested_value = payload.get("extra_proposition")
                nested_proposition = (
                    None
                    if nested_value is None
                    else parse_cbit_tuple(str(nested_value))
                )
                data_kind = payload.get("data_kind")
                data_value = payload.get("data_value")
                if data_kind is None and data_value is None:
                    data = None
                elif (
                    not isinstance(data_kind, str)
                    or not data_kind.strip()
                    or not isinstance(data_value, str)
                    or not data_value.strip()
                ):
                    raise ValueError(
                        "typed data kind and value must be provided together"
                    )
                else:
                    data = parse_structured_data(data_kind, data_value)
                if (
                    nested_proposition is not None
                    and nested_proposition.context is not None
                    and nested_proposition.context != context_value
                ):
                    raise ValueError(
                        "the shared proposition must use the outer CBIT context"
                    )
                frequency_value = payload.get("frequency")
                prevalence_value = payload.get("prevalence")
                try:
                    frequency = (
                        None
                        if not frequency_value
                        else FrequencyQualifier(str(frequency_value))
                    )
                except ValueError as error:
                    allowed = ", ".join(item.value for item in FrequencyQualifier)
                    raise ValueError(
                        f"frequency must be one of: {allowed}"
                    ) from error
                try:
                    prevalence = (
                        None
                        if not prevalence_value
                        else PrevalenceQualifier(str(prevalence_value))
                    )
                except ValueError as error:
                    allowed = ", ".join(item.value for item in PrevalenceQualifier)
                    raise ValueError(
                        f"prevalence must be one of: {allowed}"
                    ) from error
                value = CBitInput(
                    str(payload.get("subject", "")),
                    str(payload.get("predicate", "")),
                    str(payload.get("object", "")),
                    payload.get("extra_role"),
                    payload.get("extra_value"),
                    payload.get("modifier"),
                    context_value,
                    nested_proposition,
                    data,
                    frequency,
                    prevalence,
                )
                if path == "/api/observe":
                    return 200, self.interface.observe(value, markers=tuple(payload.get("markers", ())))
                cbit, evidence = self.interface.assert_cbit(
                    value,
                    source=str(payload.get("source", "")),
                    confidence=float(payload.get("confidence", 1.0)),
                )
                return 200, {"cbit": cbit, "evidence": evidence}
            if path == "/api/assert-text":
                return 200, self.interface.assert_text(
                    str(payload.get("text", "")),
                    source=str(payload.get("source", "developer-workbench")),
                )
            if path == "/api/register-category-rule":
                predicate = str(payload.get("predicate", "")).strip()
                rule = category_transitivity_rule(predicate=predicate)
                self.interface.register_rule(rule)
                return 200, rule.review_summary()
            if path == "/api/register-transitivity-rule":
                predicate = str(payload.get("predicate", "")).strip()
                scope_value = payload.get("scope")
                quantification_value = payload.get("quantification")
                rule = transitivity_rule(
                    predicate=predicate,
                    name=str(payload.get("name", f"transitivity: {predicate}")),
                    scope=None if not scope_value else Scope(str(scope_value)),
                    quantification=(
                        None
                        if not quantification_value
                        else Quantification(str(quantification_value))
                    ),
                    polarity=Polarity.POSITIVE,
                )
                self.interface.register_rule(rule)
                return 200, rule.review_summary()
            if path == "/api/infer":
                result = self.interface.infer(
                    max_inferences=int(payload.get("max_inferences", 1000))
                )
                return 200, result
            if path == "/api/inspect":
                identifier = str(payload.get("id", ""))
                record = self.interface.inspect(identifier)
                explanation = self.interface.explain(identifier)
                return 200, {"record": record, "explanation": explanation}
            if path == "/api/compare":
                return 200, self.interface.compare(
                    str(payload.get("left_id", "")),
                    str(payload.get("right_id", "")),
                )
            if path == "/api/hypothesize":
                return 200, self.interface.hypothesize(
                    str(payload.get("target_kind", "")),
                    str(payload.get("target_id", "")),
                    str(payload.get("interpretation", "")),
                    context=payload.get("context"),
                )
            if path == "/api/scenarios/run":
                return 200, run_scenario(str(payload.get("id", "")))
            if path == "/api/lexicon/lookup":
                try:
                    lexicon = OpenEnglishWordNet(self.lexical_database)
                except FileNotFoundError as error:
                    return 409, {"error": str(error)}
                term = str(payload.get("term", ""))
                pos = str(payload.get("part_of_speech", "")) or None
                senses = lexicon.lookup(term, part_of_speech=pos)
                results = []
                for sense in senses:
                    hierarchy = None
                    if sense.part_of_speech == "n":
                        closure = lexicon.hypernym_closure(sense.synset_id, max_nodes=100)
                        hierarchy = {
                            "complete": closure.complete,
                            "stop_reason": closure.stop_reason,
                            "ancestors": [
                                {"depth": depth, "synset_id": parent.synset_id,
                                 "members": parent.members, "definition": parent.definition}
                                for depth, parent in closure.ancestors
                            ],
                        }
                    results.append({
                        "sense_id": sense.sense_id, "synset_id": sense.synset_id,
                        "lemma": sense.lemma, "part_of_speech": sense.part_of_speech,
                        "definition": sense.definition, "examples": sense.examples,
                        "members": sense.members, "relations": sense.relations,
                        "sense_metadata": sense.sense_metadata, "hypernym_hierarchy": hierarchy,
                    })
                return 200, {"input": {"term": term, "part_of_speech": pos},
                              "source": lexicon.metadata(), "sense_count": len(results),
                              "senses": results,
                              "note": "Lexical reference data; candidate senses are not asserted facts."}
            if path == "/api/native-cbit/search":
                return 200, self._search_native_base(
                    str(payload.get("term", "")),
                    str(payload.get("part_of_speech", "")) or None,
                )
            if path == "/api/conceptnet/search":
                return 200, self._search_conceptnet(
                    str(payload.get("term", "")),
                    relation=str(payload.get("relation", "")) or None,
                    limit=int(payload.get("limit", 100)),
                )
            if path == "/api/knowledge/status":
                return 200, self._knowledge_status()
            if path == "/api/conceptnet/import":
                result = self._import_conceptnet_assertion(
                    str(payload.get("assertion_uri", ""))
                )
                self.persist()
                return 200, result
            if path == "/api/conceptnet/import-all":
                result = self._import_all_conceptnet_for_term(
                    str(payload.get("term", ""))
                )
                self.persist()
                return 200, result
            if path == "/api/native-cbit/import":
                result = self._import_native_cbit(str(payload.get("cbit_id", "")))
                self.persist()
                return 200, result
            if path == "/api/native-cbit/category":
                return 200, self._native_category_check(
                    str(payload.get("term", "")), str(payload.get("category", ""))
                )
            if path == "/api/native-cbit/senses":
                return 200, self._native_sense_options(str(payload.get("term", "")))
            if path == "/api/native-cbit/ask":
                return 200, self._native_ask_cbit(
                    str(payload.get("subject_id", "")),
                    str(payload.get("predicate", "")),
                    str(payload.get("object_id", "")),
                )
            if path == "/api/restore":
                lexical_base = (
                    OpenEnglishWordNet(self.lexical_database)
                    if Path(self.lexical_database).is_file()
                    else None
                )
                interface = DeveloperInterface.restore(payload, lexical_base=lexical_base)
                self.interface = interface
                return 200, {"restored": True, **self.state()}
            if path == "/api/reset":
                self.interface = self._new_interface()
                return 200, {"reset": True}
            return 404, {"error": "endpoint not found"}


def make_handler(workbench: DeveloperWorkbench):
    class Handler(BaseHTTPRequestHandler):
        server_version = "EruWorkbench/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # Keep the local dev server quiet except for explicit errors.
            return

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                self._send(200, _PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/guide":
                guide_path = Path(__file__).resolve().parents[2] / "docs" / "WORKBENCH_USER_GUIDE.md"
                try:
                    guide = guide_path.read_bytes()
                except OSError as error:
                    self._json(500, {"error": f"could not read workbench guide: {error}"})
                    return
                self._send(200, guide, "text/markdown; charset=utf-8")
                return
            if path == "/api/state":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/knowledge/status":
                status, value = workbench.handle(path, {})
                self._json(status, value)
                return
            if path == "/api/tools":
                self._json(200, workbench.tool_catalog())
                return
            if path == "/api/scenarios":
                self._json(200, list_scenarios())
                return
            if path == "/api/snapshot":
                snapshot = workbench.snapshot()
                body = json.dumps(snapshot, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", "attachment; filename=eru-workspace.json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)
                return
            self._json(404, {"error": "endpoint not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 1_000_000:
                    raise ValueError("request body must be between 1 byte and 1 MB")
                raw = self.rfile.read(length)
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    raise TypeError("request body must be a JSON object")
                status, result = workbench.handle(path, payload)
                if (
                    status == 200
                    and path not in _READ_ONLY_POST_ENDPOINTS
                    and not _is_read_only_reasoning_command(path, payload)
                ):
                    workbench.persist()
                self._json(status, result)
            except (ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
                self._json(400, {"error": str(error)})
            except Exception as error:  # return useful dev feedback, keep server alive
                self._json(500, {"error": f"{type(error).__name__}: {error}"})

        def _json(self, status: int, value: Any) -> None:
            body = json.dumps(_json_value(value), indent=2).encode("utf-8")
            self._send(status, body, "application/json; charset=utf-8")

    return Handler


def serve(
    host: str = "127.0.0.1",
    port: int = 8765,
    workspace_path: str | Path = "data/eru_workbench_workspace.json",
) -> None:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("the developer workbench only binds to loopback addresses")
    workbench = DeveloperWorkbench(workspace_path=workspace_path)
    server = ThreadingHTTPServer((host, port), make_handler(workbench))
    print(f"Eru Developer Workbench running at http://{host}:{port}/")
    print(f"Workspace autosaves to {workbench.workspace_path}")
    print("Press Ctrl+C to stop the local server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Eru Developer Workbench.")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local Eru developer workbench")
    parser.add_argument("--host", default="127.0.0.1", help="loopback host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--workspace",
        default="data/eru_workbench_workspace.json",
        help="local autosave snapshot path (default: data/eru_workbench_workspace.json)",
    )
    args = parser.parse_args()
    serve(args.host, args.port, args.workspace)


if __name__ == "__main__":
    main()
