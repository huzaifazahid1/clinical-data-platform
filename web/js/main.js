// Starts the parts of the page. The tool never waits for the scene, and survives without it.

import { getOptions } from "./api.js";
import { byId, formatNumber } from "./dom.js";
import { startReport } from "./report.js";
import { showToolError, startTool } from "./tool.js";

const DOTS_WITHOUT_DATA = 2000;
const NO_STORY = { showCloud() {}, showRefusal() {}, showAnswer() {} };

async function startScene(patients) {
  if (new URLSearchParams(window.location.search).get("scene") === "off") return NO_STORY;
  try {
    const [{ createScene }, { startStory }] = await Promise.all([import("./scene.js"), import("./story.js")]);
    return startStory(createScene(byId("scene"), patients));
  } catch (error) {
    console.warn("The dots are switched off:", error.message);
    return NO_STORY;
  }
}

startReport();
try {
  const options = await getOptions();
  document.title = options.product;
  document.querySelector(".product").textContent = options.product;
  if (options.total_patients) byId("stat-patients").textContent = formatNumber(options.total_patients);
  startTool(options, await startScene(options.total_patients ?? DOTS_WITHOUT_DATA));
} catch (error) {
  startScene(DOTS_WITHOUT_DATA);
  showToolError(error);
}
