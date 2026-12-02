// Small enhancements for the static showcase page. The page works without JavaScript (diagram tabs fall back to the default diagram).
(function () {
  "use strict";
  var menu = document.getElementById("menu"), burger = document.getElementById("burger");
  burger.addEventListener("click", function () {
    var open = menu.classList.toggle("open");
    burger.setAttribute("aria-expanded", String(open));
  });
  menu.addEventListener("click", function () { menu.classList.remove("open"); burger.setAttribute("aria-expanded", "false"); });

  var diagrams = [
    ["Use case", "use_case_diagram.svg"], ["Class", "class_diagram.svg"], ["Activity", "activity_diagram.svg"], ["Sequence", "sequence_diagram.svg"],
    ["App workflow", "application_workflow.svg"], ["Trip workflow", "trip_planner_workflow.svg"], ["Budget workflow", "budget_manager_workflow.svg"]
  ];
  var tabs = document.getElementById("uml-tabs"), img = document.getElementById("uml-img");
  diagrams.forEach(function (d, i) {
    var b = document.createElement("button");
    b.type = "button"; b.textContent = d[0]; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", String(i === 0));
    b.addEventListener("click", function () {
      img.src = "docs/diagrams/" + d[1]; img.alt = d[0] + " diagram";
      tabs.querySelectorAll("button").forEach(function (x) { x.setAttribute("aria-selected", String(x === b)); });
    });
    tabs.appendChild(b);
  });

  var box = document.getElementById("lightbox"), big = box.querySelector("img");
  document.getElementById("gallery").addEventListener("click", function (e) {
    var t = e.target.closest("img"); if (!t) return;
    big.src = t.src; big.alt = t.alt; box.hidden = false;
  });
  box.addEventListener("click", function () { box.hidden = true; });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") box.hidden = true; });
})();
