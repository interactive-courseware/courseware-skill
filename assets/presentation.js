const pages = Array.from(document.querySelectorAll("figure"));
const selector = document.querySelector("select");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const transcript = document.querySelector(".transcript");
function showPage() {
  const requested = Number(location.hash.slice(1)) || 1;
  const index = Math.min(pages.length, Math.max(1, Math.trunc(requested))) - 1;
  pages.forEach((page, position) => { page.hidden = position !== index; });
  selector.selectedIndex = index;
  previous.disabled = index === 0;
  next.disabled = index === pages.length - 1;
  document.querySelector("output").textContent = (index + 1) + " / " + pages.length;
  document.querySelector("#page-text").replaceChildren(pages[index].querySelector("template").content.cloneNode(true));
}
function go(index) {
  location.hash = String(Math.min(pages.length, Math.max(1, index + 1)));
}
selector.addEventListener("change", () => go(selector.selectedIndex));
previous.addEventListener("click", () => go(selector.selectedIndex - 1));
next.addEventListener("click", () => go(selector.selectedIndex + 1));
document.addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || ["SELECT","INPUT","TEXTAREA","BUTTON","A","SUMMARY"].includes(event.target.tagName)) return;
  const targets = {ArrowRight:selector.selectedIndex+1,ArrowLeft:selector.selectedIndex-1,Home:0,End:pages.length-1," ":selector.selectedIndex+1};
  if (Object.hasOwn(targets,event.key)) { event.preventDefault(); go(targets[event.key]); }
});
const fullscreen = document.querySelector("#fullscreen");
if (document.fullscreenEnabled) fullscreen.addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen();
});
else fullscreen.hidden = true;
document.addEventListener("fullscreenchange", () => { fullscreen.textContent = document.fullscreenElement ? "退出全屏" : "全屏"; });
transcript.open = matchMedia("(max-width:650px)").matches;
window.addEventListener("hashchange", showPage);
showPage();
