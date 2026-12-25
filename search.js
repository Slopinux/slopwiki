// The adjacent HTML list is also the complete, script-free index.
(() => {
  const label = document.getElementById("wiki:search");
  const input = label.querySelector("input");
  const output = label.querySelector("output");
  const fold = text => text.normalize("NFC").toLowerCase();
  const rows = Array.from(label.nextElementSibling.children, li =>
    [li, fold(li.textContent + " " + li.dataset.terms)]);
  function filter() {
    const words = fold(input.value).trim().split(/\s+/);
    let count = 0;
    for (const [li, terms] of rows) {
      li.hidden = !words.every(word => terms.includes(word));
      if (!li.hidden) count++;
    }
    output.value = `${count} / ${rows.length}`;
  }
  input.addEventListener("input", filter);
  filter();
  label.hidden = false;
})();
