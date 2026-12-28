// Ties the dots to the scroll position. In the tool, the dots follow the answer instead.

// Words rise into place as they arrive. "from" leaves them visible if the animation never runs.
function revealWords(gsap) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  gsap.from(".hero .words > *", { y: 34, opacity: 0, duration: 0.9, stagger: 0.12, ease: "power3.out" });
  for (const words of document.querySelectorAll(".scene-step .words")) {
    gsap.from(words.children, {
      y: 40, opacity: 0, duration: 0.7, stagger: 0.09, ease: "power3.out",
      scrollTrigger: { trigger: words, start: "top 80%" },
    });
  }
}

export function startStory(scene) {
  const { gsap, ScrollTrigger } = window;
  const sections = [...document.querySelectorAll("[data-formation]")];
  let toolState = () => scene.showCloud();

  function enter(section) {
    scene.setStage(section.querySelector(".stage"));
    if (section.dataset.formation === "tool") toolState();
    else scene.showStory(section.dataset.formation);
  }

  enter(sections[0]);
  gsap.registerPlugin(ScrollTrigger);
  revealWords(gsap);
  for (const section of sections) {
    ScrollTrigger.create({
      trigger: section,
      start: "top 55%",
      end: "bottom 55%",
      onEnter: () => enter(section),
      onEnterBack: () => enter(section),
    });
  }

  // The tool calls these. The last one is replayed when the reader scrolls back to the tool.
  const remember = (show) => {
    toolState = show;
    if (window.location.hash === "#tool" || isToolOnScreen()) show();
  };
  const tool = document.getElementById("tool");
  const isToolOnScreen = () => tool.getBoundingClientRect().top < window.innerHeight * 0.55;
  return {
    showCloud: () => remember(() => scene.showCloud()),
    showRefusal: () => remember(() => scene.showRefusal()),
    showAnswer: (counts) => remember(() => scene.showAnswer(counts)),
  };
}
