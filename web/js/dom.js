// Two small helpers for building page parts without putting server text into HTML.

export const byId = (id) => document.getElementById(id);

export function make(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

export const formatNumber = (number) => number.toLocaleString("en-US");
