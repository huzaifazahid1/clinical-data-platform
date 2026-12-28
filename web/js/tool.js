// The question tool: filters in, answer or refusal out. Works without the 3D scene.

import { countPatients, suggestFilters } from "./api.js";
import { byId, formatNumber, make } from "./dom.js";

// The question from the challenge, as filters. The answer comes from the API.
const CHALLENGE = {
  condition_code: "44054006",
  drug: "metformin",
  min_age_at_drug_start: 18,
  lab: { code: "4548-4", op: ">", value: 5.7, timing: "after_first_drug" },
};

const FIELD_OF_PROBLEM = {
  condition_code: "condition",
  drug: "drug",
  min_age_at_drug_start: "min-age",
  max_age_at_drug_start: "max-age",
  lab: "value",
  "lab.code": "lab",
  "lab.op": "op",
  "lab.value": "value",
};

const filterForm = byId("filters");
const result = byId("result");
let labUnits = {};
let answeredFor = null; // the filters behind the answer on screen
let scene;

function fillSelect(select, items, value, label) {
  for (const item of items) {
    const option = make("option", label(item));
    option.value = value(item);
    select.append(option);
  }
}

function readNumber(id) {
  const text = byId(id).value.trim();
  return text === "" ? undefined : Number(text);
}

function readFilters() {
  const filters = {};
  const gender = filterForm.elements.gender.value;
  if (byId("condition").value) filters.condition_code = byId("condition").value;
  if (gender) filters.gender = gender;
  if (byId("drug").value) {
    filters.drug = byId("drug").value;
    filters.min_age_at_drug_start = readNumber("min-age");
    filters.max_age_at_drug_start = readNumber("max-age");
  }
  if (byId("lab").value) {
    filters.lab = { code: byId("lab").value, timing: byId("timing").value };
    if (byId("op").value) {
      filters.lab.op = byId("op").value;
      filters.lab.value = readNumber("value");
    }
  }
  return filters; // undefined values are dropped when this becomes JSON
}

function writeFilters(filters) {
  const lab = filters.lab ?? {};
  byId("condition").value = filters.condition_code ?? "";
  for (const radio of filterForm.elements.gender) radio.checked = radio.value === (filters.gender ?? "");
  byId("drug").value = filters.drug ?? "";
  byId("min-age").value = filters.min_age_at_drug_start ?? "";
  byId("max-age").value = filters.max_age_at_drug_start ?? "";
  byId("lab").value = lab.code ?? "";
  byId("op").value = lab.op ?? "";
  byId("value").value = lab.value ?? "";
  byId("timing").value = lab.timing ?? "any_time";
  refreshFields();
}

const textOf = (id) => byId(id).selectedOptions[0].textContent;

// One removable chip for every filter in use, so nothing can apply unnoticed.
function describe(filters) {
  const chips = [];
  const add = (label, ...remove) => chips.push({ label, remove });
  if (filters.condition_code) add(textOf("condition"), "condition_code");
  if (filters.gender) add(filters.gender === "F" ? "Women" : "Men", "gender");
  if (filters.drug) add(`Took ${filters.drug}`, "drug", "min_age_at_drug_start", "max_age_at_drug_start");
  if (filters.min_age_at_drug_start !== undefined) add(`Age ${filters.min_age_at_drug_start} or over`, "min_age_at_drug_start");
  if (filters.max_age_at_drug_start !== undefined) add(`Age ${filters.max_age_at_drug_start} or under`, "max_age_at_drug_start");
  if (filters.lab) {
    const { op, value, timing } = filters.lab;
    const test = op ? `${textOf("lab")} ${textOf("op")} ${value ?? "?"} ${byId("unit").textContent}` : `${textOf("lab")} tested`;
    add(timing === "after_first_drug" ? `${test}, after first dose` : test, "lab");
  }
  return chips;
}

function removeFilters(names) {
  const filters = readFilters();
  for (const name of names) delete filters[name];
  // A test "after the first dose" means nothing without a drug.
  if (!filters.drug && filters.lab) filters.lab.timing = "any_time";
  writeFilters(filters);
}

function showChips(filters) {
  const chips = describe(filters).map(({ label, remove }) => {
    const chip = make("button", label, "chip");
    chip.type = "button";
    chip.setAttribute("aria-label", `Remove filter: ${label}`);
    const cross = make("b", "×");
    cross.setAttribute("aria-hidden", "true");
    chip.append(cross);
    chip.addEventListener("click", () => removeFilters(remove));
    return chip;
  });
  byId("chips").replaceChildren(...(chips.length ? chips : [make("span", "No filters yet", "hint")]));
}

// Say clearly when the answer on screen belongs to other filters.
function markStale(filters) {
  if (answeredFor === null) return;
  const stale = JSON.stringify(filters) !== answeredFor;
  if (stale === result.classList.contains("stale")) return;
  result.classList.toggle("stale", stale);
  if (stale) {
    result.prepend(make("p", "Filters changed. Press Count patients for a new answer.", "changed"));
    scene.showCloud();
  } else {
    result.querySelector(".changed")?.remove();
  }
}

// Switch off fields that mean nothing yet, so a filter is never ignored silently.
function refreshFields() {
  const hasDrug = byId("drug").value !== "";
  const hasLab = byId("lab").value !== "";
  byId("min-age").disabled = byId("max-age").disabled = !hasDrug;
  document.querySelector("[data-needs-drug]").hidden = hasDrug;
  byId("op").disabled = !hasLab;
  byId("value").disabled = !hasLab || byId("op").value === "";
  byId("timing").disabled = !hasLab || !hasDrug;
  if (!hasDrug) byId("timing").value = "any_time";
  byId("unit").textContent = labUnits[byId("lab").value] ?? "";
  for (const field of filterForm.querySelectorAll("[aria-invalid]")) field.removeAttribute("aria-invalid");
  for (const id of ["condition", "drug", "min-age", "max-age", "lab", "op", "value"]) {
    byId(id).classList.toggle("set", !byId(id).disabled && byId(id).value !== "");
  }
  const filters = readFilters();
  showChips(filters);
  markStale(filters);
}

function show(...parts) {
  result.classList.remove("stale");
  answeredFor = null;
  result.replaceChildren(...parts);
}

function showEmpty() {
  byId("ask-status").replaceChildren();
  show(make("p", "No question yet", "result-title"),
    make("p", "Set at least one filter and press Count patients. The answer appears here."));
  scene.showCloud();
}

function showAnswer(reply) {
  const answer = make("p", "", "answer");
  answer.append(make("strong", formatNumber(reply.count)), make("span", "patients match"));
  const trail = make("ol", "", "trail");
  for (const step of reply.trail) {
    const row = make("li");
    const bar = make("i");
    bar.style.setProperty("--share", `${(100 * step.count) / reply.trail[0].count}%`);
    row.append(make("b", formatNumber(step.count)), make("span", step.label), bar);
    trail.append(row);
  }
  show(answer, trail);
  answeredFor = JSON.stringify(readFilters());
  scene.showAnswer(reply.trail.map((step) => step.count));
}

function showRefusal(reply) {
  show(make("p", "Not shown", "result-title danger"), make("p", reply.message),
    make("p", "Either fewer than 10 patients match, or the answer is too close to one already given. "
      + "We don't say which, because that would be a clue too.", "hint"));
  answeredFor = JSON.stringify(readFilters());
  scene.showRefusal();
}

function showProblems(problems) {
  const list = make("ul");
  for (const { field, problem } of problems) {
    const input = byId(FIELD_OF_PROBLEM[field] ?? "");
    const name = input && document.querySelector(`label[for="${input.id}"]`).firstChild.textContent.trim();
    const text = problem.replace(/^Value error, /, "");
    list.append(make("li", name ? `${name}: ${text}` : text));
    input?.setAttribute("aria-invalid", "true");
  }
  show(make("p", "Check the filters", "result-title"), list);
}

function showError(error) {
  const text = error instanceof TypeError ? "The server is not running. Start it, then try again." : error.message;
  show(make("p", "No answer", "result-title"), make("p", text));
}

function localProblems(filters) {
  if (filters.lab?.op && (filters.lab.value === undefined || Number.isNaN(filters.lab.value))) {
    return [{ field: "lab.value", problem: "Enter a number" }];
  }
  return [];
}

async function count(event) {
  event.preventDefault();
  refreshFields();
  const filters = readFilters();
  const problems = localProblems(filters);
  if (problems.length) return showProblems(problems);

  const button = byId("count");
  button.disabled = true;
  show(make("p", "Counting", "result-title"));
  try {
    const reply = await countPatients(filters);
    if (reply.status === "ok") showAnswer(reply);
    else if (reply.status === "refused") showRefusal(reply);
    else showProblems(reply.problems);
  } catch (error) {
    showError(error);
  } finally {
    button.disabled = false;
  }
  // On a narrow screen the answer is below the form.
  if (result.getBoundingClientRect().top > window.innerHeight * 0.8) result.closest(".result").scrollIntoView();
}

async function ask(event) {
  event.preventDefault();
  const status = byId("ask-status");
  const button = event.target.querySelector("button");
  button.disabled = true;
  status.replaceChildren(make("p", "Reading your question"));
  try {
    const reply = await suggestFilters(byId("question").value);
    if (reply.status === "ok") {
      writeFilters(reply.filters);
      const parts = [make("p", "Filters filled in. Check them, then press Count patients.")];
      if (reply.not_understood.length) {
        parts.push(make("p", `Not covered by any filter: ${reply.not_understood.join("; ")}`, "strong"));
      }
      status.replaceChildren(...parts);
    } else {
      status.replaceChildren(make("p", reply.message ?? "Type a question of 3 to 500 characters."));
    }
  } catch {
    status.replaceChildren(make("p", "The question could not be sent. The filters below still work."));
  } finally {
    button.disabled = false;
  }
}

export function startTool(options, sceneControls) {
  scene = sceneControls;
  fillSelect(byId("condition"), options.conditions, (item) => item.code, (item) => item.name);
  fillSelect(byId("drug"), options.drugs, (item) => item.name, (item) => item.name);
  fillSelect(byId("lab"), options.labs, (item) => item.code, (item) => item.name);
  labUnits = Object.fromEntries(options.labs.map((lab) => [lab.code, lab.unit]));

  byId("ask").hidden = !options.ask_available;
  byId("ask-off").hidden = options.ask_available;
  byId("ask").addEventListener("submit", ask);

  const hasChallenge = options.conditions.some((item) => item.code === CHALLENGE.condition_code)
    && options.drugs.some((item) => item.name === CHALLENGE.drug)
    && options.labs.some((item) => item.code === CHALLENGE.lab.code);
  byId("example").hidden = !hasChallenge;
  byId("example").addEventListener("click", () => writeFilters(CHALLENGE));
  byId("clear").addEventListener("click", () => { writeFilters({}); showEmpty(); });

  filterForm.addEventListener("submit", count);
  filterForm.addEventListener("input", refreshFields);
  refreshFields();
  showEmpty();
}

export function showToolError(error) {
  byId("count").disabled = true;
  byId("example").hidden = true;
  showError(error);
}
