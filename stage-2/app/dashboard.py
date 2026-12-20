"""The operations dashboard (spec stage 2, "Dashboard"): one self-contained page.

The page loads nothing from any other host. Its script reads `GET /summary` and
`GET /exposures` from the same service with the token typed into it. Nothing of the fleet is
shown until a read with that token succeeds, and nothing is shown with an error.
"""

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>Exposure dashboard</title>
<style>
  body { font: 14px/1.4 system-ui, sans-serif; margin: 24px; color: #1d2330; }
  h1 { font-size: 20px; margin: 0 0 16px; }
  form, .filter { display: flex; gap: 8px; align-items: center; margin-bottom: 12px; }
  input { width: 22em; padding: 4px 6px; }
  button, select { padding: 4px 10px; }
  [hidden] { display: none !important; }
  #error { color: #a8071a; background: #fff1f0; border: 1px solid #ffa39e; padding: 8px;
           margin-bottom: 12px; }
  .cards { display: flex; gap: 12px; margin: 12px 0; flex-wrap: wrap; }
  .card { border: 1px solid #d0d7de; border-radius: 6px; padding: 8px 14px; min-width: 8em; }
  .card span { display: block; font-size: 22px; font-weight: 600; }
  table { border-collapse: collapse; }
  th, td { border-bottom: 1px solid #e5e7eb; padding: 4px 10px; text-align: left; }
  td.state-exploited { color: #a8071a; font-weight: 600; }
  td.state-overdue { color: #ad6800; font-weight: 600; }
</style>
</head>
<body>
<h1>Exposure</h1>
<form id="login" autocomplete="off">
  <label for="token">Ops token</label>
  <input id="token" type="text" data-testid="dashboard-token" spellcheck="false">
  <button type="submit" data-testid="dashboard-open">Open</button>
  <button type="button" id="refresh" data-testid="dashboard-refresh">Refresh</button>
</form>
<div id="error" role="alert" data-testid="dashboard-error" hidden></div>
<div class="filter">
  <label for="ecosystem">Ecosystem</label>
  <select id="ecosystem" data-testid="exposures-ecosystem">
    <option value="">every ecosystem</option>
    <option value="plain">plain</option>
    <option value="wren">wren</option>
    <option value="heron">heron</option>
    <option value="crane">crane</option>
  </select>
</div>
<section id="fleet" hidden>
  <div class="cards">
    <div class="card">Day<span data-testid="summary-day"></span></div>
    <div class="card">Open exposures<span data-testid="summary-open-exposures"></span></div>
    <div class="card">Overdue<span data-testid="summary-overdue"></span></div>
    <div class="card">Exploited open<span data-testid="summary-exploited-open"></span></div>
    <div class="card">Risk<span data-testid="summary-risk"></span></div>
  </div>
  <table>
    <thead><tr><th>Deployment</th><th>Advisory</th><th>Package</th><th>Version</th>
      <th>Due</th><th>State</th></tr></thead>
    <tbody data-testid="exposures"></tbody>
  </table>
</section>
<script>
"use strict";
(function () {
  var FIELDS = ["day", "open_exposures", "overdue", "exploited_open", "risk"];
  var tokenInput = document.getElementById("token");
  var select = document.getElementById("ecosystem");
  var errorBox = document.getElementById("error");
  var fleet = document.getElementById("fleet");
  var rows = document.querySelector("[data-testid='exposures']");
  var token = null;       // the token of the last open
  var serial = 0;         // only the newest read may change the page

  function hideFleet() {
    fleet.hidden = true;
    rows.textContent = "";
    FIELDS.forEach(function (name) { field(name).textContent = ""; });
  }
  function field(name) {
    return document.querySelector("[data-testid='summary-" + name.replace(/_/g, "-") + "']");
  }
  function fail(message) {
    hideFleet();
    errorBox.textContent = message;
    errorBox.hidden = false;
  }
  function get(path, bearer) {
    return fetch(path, {headers: {"Authorization": "Bearer " + bearer}, cache: "no-store"})
      .then(function (response) {
        return response.text().then(function (body) { return {status: response.status, body: body}; });
      });
  }
  function integers(body) {
    // Read the summary's integers from the text itself, so no number loses digits.
    var out = {};
    FIELDS.forEach(function (name) {
      var found = new RegExp('"' + name + '"\\\\s*:\\\\s*(-?[0-9]+)').exec(body);
      out[name] = found ? found[1] : "";
    });
    return out;
  }
  function cell(row, id, suffix, value) {
    var td = document.createElement("td");
    if (suffix) { td.setAttribute("data-testid", id + "-" + suffix); }
    td.textContent = value;
    row.appendChild(td);
    return td;
  }
  function show(summary, exposures) {
    FIELDS.forEach(function (name) { field(name).textContent = summary[name]; });
    rows.textContent = "";
    exposures.slice(0, 50).forEach(function (e) {
      var id = "exposure-" + e.deployment_id + "/" + e.advisory_id;
      var row = document.createElement("tr");
      row.setAttribute("data-testid", id);
      var state = e.exploited ? "exploited" : (e.overdue ? "overdue" : "open");
      cell(row, id, "", e.deployment_id);
      cell(row, id, "", e.advisory_id);
      cell(row, id, "package", e.ecosystem + " " + e.package);
      cell(row, id, "version", e.version);
      cell(row, id, "due", String(e.fix_by));
      cell(row, id, "state", state).className = "state-" + state;
      rows.appendChild(row);
    });
    errorBox.hidden = true;
    errorBox.textContent = "";
    fleet.hidden = false;
  }
  function read(bearer) {
    var mine = ++serial;
    var query = "limit=50" + (select.value ? "&ecosystem=" + encodeURIComponent(select.value) : "");
    return Promise.all([get("/summary", bearer), get("/exposures?" + query, bearer)])
      .then(function (answers) {
        if (mine !== serial) { return; }
        var summary = answers[0], listed = answers[1];
        if (summary.status === 401 || summary.status === 403 ||
            listed.status === 401 || listed.status === 403) {
          token = null;
          fail("That token is not the operations token.");
          return;
        }
        if (summary.status !== 200 || listed.status !== 200) {
          fail("The service answered " + summary.status + " and " + listed.status + ".");
          return;
        }
        show(integers(summary.body), JSON.parse(listed.body).exposures || []);
      })
      .catch(function () {
        if (mine === serial) { fail("The service could not be reached."); }
      });
  }
  document.getElementById("login").addEventListener("submit", function (event) {
    event.preventDefault();
    token = tokenInput.value;
    read(token);
  });
  document.getElementById("refresh").addEventListener("click", function () {
    if (token === null) { token = tokenInput.value; }
    read(token);
  });
  select.addEventListener("change", function () {
    if (token !== null) { read(token); }
  });
}());
</script>
</body>
</html>
""".encode("utf-8")
