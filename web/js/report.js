// The cleaning report. Every number comes from the API.

import { getReport } from "./api.js";
import { byId, formatNumber, make } from "./dom.js";

const GROUPS = [["removed", "Removed"], ["changed", "Changed"], ["flagged", "Kept, but flagged"]];

// A hidden number is a patient count under 10.
const rowsText = (number) => (number === null ? "hidden" : formatNumber(number));

function makeTable(headings, rows, className = "") {
  const table = make("table", "", className);
  const head = make("tr");
  for (const [text, isNumber] of headings) {
    const cell = make("th", text, isNumber ? "number" : "");
    cell.scope = "col";
    head.append(cell);
  }
  table.createTHead().append(head);
  const body = table.createTBody();
  for (const cells of rows) {
    const row = make("tr");
    cells.forEach((text, index) => {
      const isNumber = headings[index][1];
      row.append(make(index === 0 && className === "" ? "th" : "td", text, isNumber ? "number" : ""));
    });
    body.append(row);
  }
  const wrap = make("div", "", "table-wrap");
  wrap.append(table);
  return wrap;
}

export async function startReport() {
  let report;
  try {
    report = await getReport();
  } catch {
    byId("cleaned-lead").textContent = "The cleaning report is not available right now.";
    return;
  }
  const total = report.files.reduce((sum, file) => sum + (file.rows_in ?? 0), 0);
  byId("stat-rows").textContent = formatNumber(total);
  const removed = report.files.reduce((sum, file) => sum + (file.rows_removed ?? 0), 0);
  byId("cleaned-lead").textContent =
    `${formatNumber(total)} rows went in and ${formatNumber(removed)} were removed. For every file, rows in equals rows kept plus rows removed.`;

  const parts = [makeTable(
    [["File", false], ["Rows in", true], ["Kept", true], ["Removed", true]],
    report.files.map((file) => [file.file, rowsText(file.rows_in), rowsText(file.rows_kept), rowsText(file.rows_removed)]),
  )];
  for (const [action, title] of GROUPS) {
    const rules = report.rules.filter((rule) => rule.action === action);
    if (!rules.length) continue;
    parts.push(make("h3", title), makeTable(
      [["Reason", false], ["File", false], ["Rows", true]],
      rules.map((rule) => [rule.reason, rule.file, rowsText(rule.rows)]),
      "rules",
    ));
  }
  byId("report").replaceChildren(...parts);
}
