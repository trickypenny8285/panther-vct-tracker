/* Checks the rule for showing a win rate (site/common.js). Run by tests/test_site.py; prints JSON. */
const fs = require("fs"), path = require("path"), vm = require("vm");
const page = { getElementById: () => ({}), addEventListener() {}, querySelector: () => ({}) };
const context = vm.createContext({ document: page });
const code = fs.readFileSync(path.join(__dirname, "..", "site", "common.js"), "utf8");
vm.runInContext(code + "; this.out = { likelyRange, rateShown, barCell, MAX_RANGE_POINTS };", context);
const { likelyRange, rateShown, barCell, MAX_RANGE_POINTS } = context.out;
let needed = 1;
while (!rateShown(needed / 2, needed)) needed++;
console.log(JSON.stringify({
  limit: MAX_RANGE_POINTS,
  ranges: [[1, 6], [3, 3], [0, 2], [50, 100], [500, 1000]].map(([won, n]) => likelyRange(won, n).map((x) => Math.round(x * 10) / 10)),
  shown: [[1, 6], [3, 3], [0, 2], [0, 0], [45, 90], [50, 100], [90, 100], [500, 1000]].map(([won, n]) => rateShown(won, n)),
  needed_at_half: needed,
  cell: barCell(62.5, "tip", [55.2, 69.4]),
  plain_cell: barCell(50, "tip"),
}));
