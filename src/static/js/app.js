// ---------------------------------------------------------------------------
// Every Alpine factory, every event the templates wire, and the plain helpers behind both.
// The Content-Security-Policy runs script files only: no inline script, no on* attribute, no eval.
// Alpine is its CSP build, which sees no globals: a factory is reachable only once it is in FACTORIES.
// Loaded with defer ahead of alpine-csp.min.js, so it runs before Alpine boots.
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Forms
// ---------------------------------------------------------------------------

// Merge with mergeParts, never Object.assign: fields and valuesJson are getters.
function blueprintValues(nextId) {
  return {
    values: JSON.parse((document.getElementById("values-data") || {}).textContent || "{}"),
    nextId: nextId === undefined ? null : nextId,

    // The server treats "<blueprint> #<n>" as blank and assigns the real id, so a guessed id is harmless.
    isPrefill(value) {
      var m = /^(.*) #\d+$/.exec(value), self = this;
      return !!m && Object.keys(this.blueprints).some(function (k) { return self.blueprints[k].name === m[1]; });
    },
    prefillName() {
      var box = this.$refs.name, t = this.blueprints[this.blueprintId];
      if (!box || this.nextId === null || (box.value && !this.isPrefill(box.value))) { return; }
      box.value = t ? t.name + " #" + this.nextId : "";
    },
    get fields() {
      var t = this.blueprints[this.blueprintId];
      return (t && t.fields) ? t.fields : [];
    },
    seedValues() {
      var self = this;
      this.fields.forEach(function (f) {
        if (self.values[f.key] === undefined || self.values[f.key] === null || self.values[f.key] === "") {
          self.values[f.key] = f.type === "checkbox" ? false : "";
        }
      });
    },

    // imageField is a sibling scope, so dispatch; call from $nextTick, or the picker has no listener yet.
    offerPicture() {
      if (this.nextId === null) { return; }
      var t = this.blueprints[this.blueprintId] || {};
      this.$dispatch("blueprint-picture", { thumb: t.thumb || "", full: t.image || "" });
    },

    // Only the current blueprint's keys, so a switch cannot post a stale value.
    get valuesJson() {
      var out = {}, self = this;
      this.fields.forEach(function (f) { out[f.key] = self.values[f.key]; });
      return JSON.stringify(out);
    },
  };
}

// data-site marks a non-warehouse location option (forms.LocationSelect); the forms re-assert the rule.
function _dueParts() {
  return {
    atSite: false,
    pickLocation(sel) {
      var opt = sel ? sel.options[sel.selectedIndex] : null;
      this.atSite = !!(opt && opt.dataset.site);
    },
    get dueShown() {
      return this.assignMode === "user" || (this.assignMode === "location" && this.atSite);
    },
  };
}

function itemForm(selectedId, assignMode, nextId, individualPage) {
  return mergeParts(mergeParts(blueprintValues(nextId), _dueParts()), {
    blueprintId: selectedId || "",
    assignMode: assignMode || "unassigned",
    multiple: false,
    count: 2,
    blueprints: JSON.parse(document.getElementById("blueprints-data").textContent || "{}"),
    get qtyStep() {
      var t = this.blueprints[this.blueprintId];
      return t && t.decimal ? "0.001" : "1";
    },
    // Before a blueprint is picked, the page's own kind, or a new individual item opens in the lot layout.
    get isIndividual() {
      var t = this.blueprints[this.blueprintId];
      return t ? !!t.individual : individualPage;
    },
    init() {
      this.seedValues();

      // On $nextTick: $refs.name is a child that is not walked yet.
      this.$nextTick(() => { this.prefillName(); this.offerPicture(); this.pickLocation(this.$refs.location); });
      this.$watch("blueprintId", () => { this.seedValues(); this.prefillName(); this.offerPicture(); });
    },
  });
}

function customFieldsBuilder() {
  var affectedCount = 0;
  try { affectedCount = JSON.parse(document.getElementById("affected-count").textContent || "0") || 0; } catch (e) {}
  return {
    fieldsConfirmed: false,
    affectedCount: affectedCount,
    showFieldsModal: affectedCount > 0,
    confirmFields(e) {
      this.fieldsConfirmed = true;
      this.showFieldsModal = false;
      var form = e.target.closest("form");
      this.$nextTick(function () { form.submit(); });
    },
    fields: (JSON.parse((document.getElementById("cf-data") || {}).textContent || "[]")).map(function (f) {
      return {
        key: f.key || "",
        label: f.label || "",
        type: f.type || "text",
        optionsText: (f.options || []).join(", "),
        unique: !!f.unique,
      };
    }),
    addField() {
      this.fields.push({ key: "", label: "", type: "text", optionsText: "", unique: false });
    },

    // Mirrors core.custom_fields.HAS_OPTIONS: keep both in step.
    hasOptions(f) { return f.type === "radio" || f.type === "dropdown"; },
    optionsAt: -1,
    optionsDraft: "",
    editOptions(i) {
      this.optionsDraft = this.fields[i].optionsText.split(",").map(function (s) { return s.trim(); })
        .filter(Boolean).join("\n");
      this.optionsAt = i;

      // x-show reveals on the next frame, and a hidden box cannot take focus.
      this.$nextTick(() => requestAnimationFrame(() => {
        var box = this.$refs.optionsList;
        box.focus();
        box.setSelectionRange(0, 0);
        box.scrollTop = 0;
      }));
    },
    saveOptions() {
      this.fields[this.optionsAt].optionsText = this.optionsDraft.split("\n")
        .map(function (s) { return s.trim(); }).filter(Boolean).join(", ");
      this.optionsAt = -1;
    },
    removeField(i) { this.fields.splice(i, 1); },
    moveField(i, d) {
      var j = i + d;
      if (j < 0 || j >= this.fields.length) return;
      this.fields.splice(j, 0, this.fields.splice(i, 1)[0]);
    },
    get fieldsJson() {
      var self = this;
      return JSON.stringify(this.fields.map(function (f) {
        return {
          key: f.key,
          label: f.label,
          type: f.type,
          options: self.hasOptions(f) ? f.optionsText.split(",").map(function (s) { return s.trim(); }).filter(Boolean) : [],
          unique: f.type === "text" ? !!f.unique : false,
        };
      }));
    },
  };
}

// Object.assign and spread copy a getter's value, freezing it; descriptors keep a getter a getter.
function mergeParts(base, extra) {
  return Object.defineProperties(base, Object.getOwnPropertyDescriptors(extra));
}

function schemaForm() {
  return customFieldsBuilder();
}

// Array order is the preference: rank 1 is the default a BOM sources from.
function supplierBuilder() {
  return {
    suppliers: (JSON.parse(document.getElementById("suppliers-data").textContent || "[]")).map(function (s) {
      return {
        id: s.id || null,
        supplier: s.supplier != null ? String(s.supplier) : "",
        lead_time_days: s.lead_time_days != null ? String(s.lead_time_days) : "",
        supplier_code: s.supplier_code || "",
        errors: s.errors || {},
        tiers: (s.tiers || []).map(function (t) {
          return {
            id: t.id || null,
            min_qty: t.min_qty != null ? String(t.min_qty) : "1",
            unit_price: t.unit_price != null ? String(t.unit_price) : "",
            errors: t.errors || {},
          };
        }),
      };
    }),
    addSupplier() {
      this.suppliers.push({ id: null, supplier: "", lead_time_days: "", supplier_code: "", errors: {},
                            tiers: [{ id: null, min_qty: "1", unit_price: "", errors: {} }] });
    },
    removeSupplier(i) { this.suppliers.splice(i, 1); },
    takenElsewhere(id, i) {
      return this.suppliers.some(function (s, j) { return j !== i && s.supplier === id; });
    },
    moveSupplier(i, d) {
      var j = i + d;
      if (j < 0 || j >= this.suppliers.length) return;
      var item = this.suppliers.splice(i, 1)[0];
      this.suppliers.splice(j, 0, item);
    },
    addTier(s) { s.tiers.push({ id: null, min_qty: "", unit_price: "", errors: {} }); },
    removeTier(s, j) { s.tiers.splice(j, 1); },
    get suppliersJson() {
      return JSON.stringify(this.suppliers.map(function (s) {
        return {
          id: s.id,
          supplier: s.supplier,
          lead_time_days: s.lead_time_days === "" ? null : s.lead_time_days,
          supplier_code: s.supplier_code,
          tiers: s.tiers.map(function (t) {
            return { id: t.id, min_qty: t.min_qty, unit_price: t.unit_price };
          }),
        };
      }));
    },
  };
}

function assemblyForm(assignMode, blueprintId, nextId) {
  return mergeParts(mergeParts(blueprintValues(nextId), _dueParts()),
                    _assemblyFormParts(assignMode, blueprintId));
}

function _assemblyFormParts(assignMode, blueprintId) {
  return {
    assignMode: assignMode || "unassigned",
    multiple: false,
    count: 2,
    blueprintId: blueprintId || "",
    blueprints: JSON.parse((document.getElementById("blueprints-data") || {}).textContent || "{}"),
    init() {
      this.seedValues();
      this.$nextTick(() => { this.prefillName(); this.offerPicture(); this.pickLocation(this.$refs.location); });
      this.$watch("blueprintId", () => { this.seedValues(); this.prefillName(); this.offerPicture(); });
    },
  };
}

// key is a counter, not the index, so removing a middle row cannot hand its select to the next.
function _userRows(ids, userCount) {
  var seq = 0;
  return {
    users: (ids || []).map(function (id) { seq += 1; return { key: seq, id: String(id) }; }),
    takenElsewhere(id, key) {
      return this.users.some(function (r) { return r.key !== key && r.id === id; });
    },
    get addOff() {
      return this.users.some(function (r) { return !r.id; }) || this.users.length >= userCount;
    },

    // The button's data-why-empty or data-why-all, whichever keeps it greyed.
    get addWhy() {
      var d = this.$el.dataset;
      return this.users.some(function (r) { return !r.id; }) ? d.whyEmpty : d.whyAll;
    },
    addUser() {
      if (this.addOff) { return; }
      seq += 1;
      this.users.push({ key: seq, id: "" });
    },
    removeUser(i) { this.users.splice(i, 1); },
  };
}

function maintenanceForm(target, maintainer, status, userCount) {
  var ids = JSON.parse((document.getElementById("users-data") || {}).textContent || "[]");
  return mergeParts({
    target: target || "assembly",
    maintainer: maintainer || "users",
    status: status || "planned",
  }, _userRows(ids, userCount));
}

function maintenanceBulkEdit(userCount) {
  return mergeParts(mergeParts(bulkEdit(), { target: "assembly", maintainer: "users" }),
                    _userRows([], userCount));
}

function checklistBuilder() {
  var seq = 0;
  var rows = JSON.parse((document.getElementById("checklist-data") || {}).textContent || "[]");
  return {
    tasks: rows.map(function (t) { seq += 1; return { key: seq, text: t.text || "", done: !!t.done }; }),
    addTask() { seq += 1; this.tasks.push({ key: seq, text: "", done: false }); },
    removeTask(i) { this.tasks.splice(i, 1); },
    moveTask(i, d) {
      var j = i + d;
      if (j < 0 || j >= this.tasks.length) return;
      this.tasks.splice(j, 0, this.tasks.splice(i, 1)[0]);
    },
    get tasksJson() {
      return JSON.stringify(this.tasks.map(function (t) { return { text: t.text, done: !!t.done }; }));
    },
  };
}

// ---------------------------------------------------------------------------
// Filters and columns
// ---------------------------------------------------------------------------

// Write opts.include's selectors unquoted: it sits inside the x-data attribute.
function statusFilter(path, opts) {
  opts = opts || {};
  var target = opts.target || "#table-region";
  var param = opts.param || "states";
  var include = opts.include || "[name=q]";
  var initial = {};
  try {
    initial = JSON.parse(document.getElementById(opts.seed || "status-initial").textContent || "{}");
  } catch (e) {}

  // Kept from init: inside an event handler this.$el is the element that fired, not the dropdown.
  var root = null;
  return mergeParts({
    open: !!opts.open,
    path: path,
    checked: initial,
    get csv() {
      var self = this;
      return Object.keys(this.checked).filter(function (k) { return self.checked[k]; }).join(",");
    },

    // Status boxes only: the cf: boxes share this map, and counting them would tint every page load.
    get statusKeys() {
      return Object.keys(this.checked).filter(function (k) { return k.indexOf("cf:") !== 0; });
    },
    off: {},

    // Refreshed by syncExtra: querySelectorAll in a getter is not reactive, so the tint would freeze.
    extra: false,
    dateSet: {},
    dateOn: opts.dateOn || "",
    switchOn: "",
    init() {
      var self = this;
      root = this.$el;
      root.querySelectorAll("[data-off]").forEach(function (box) { self.off[box.dataset.gkey] = true; });

      // The date switch's rule: the first group that narrows the rows opens, else the first.
      var picks = root.querySelectorAll("[data-switch]");
      for (var i = 0; i < picks.length && !this.switchOn; i++) {
        if (this.groupFiltering(picks[i].dataset.switch)) { this.switchOn = picks[i].value; }
      }
      if (!this.switchOn && picks.length) { this.switchOn = picks[0].value; }
      this.syncExtra();
      this.$watch("open", function (on) { if (!on) { self.cfOpen = {}; } });
    },
    groupFiltering(csv) {
      var self = this;
      return csv.split(",").some(function (k) { return !self.checked[k] !== !!self.off[k]; });
    },

    // [data-date] is the field itself, not datePick's box over it, which catches up a tick later.
    syncExtra() {
      var set = {};
      var dates = root.querySelectorAll("[data-date]:not([data-cf]), [data-time]");
      for (var j = 0; j < dates.length; j++) {
        if (!dates[j].disabled && dates[j].value) { set[dates[j].dataset.field] = true; }
      }
      this.dateSet = set;
      this.extra = Object.keys(set).length > 0;
    },

    // Custom fields are deliberately left out: they show as the badge, not the tint.
    get filtering() {
      var self = this;
      return this.extra || this.statusKeys.some(function (k) { return !self.checked[k] !== !!self.off[k]; });
    },
    cfOpen: {},

    // Excludes the cf:<field>:on switch, or it would count as one of the values.
    cfKeys(field) {
      var p = field ? "cf:" + field + ":" : "cf:";
      return Object.keys(this.checked).filter(function (k) {
        return k.indexOf(p) === 0 && k.slice(-3) !== ":on";
      });
    },
    cfPicked(field) {
      var self = this;
      return this.cfKeys(field).filter(function (k) { return self.checked[k]; });
    },
    get cfOn() {
      var self = this;
      return Object.keys(this.checked).some(function (k) {
        return k.indexOf("cf:") === 0 && k.slice(-3) === ":on" && self.checked[k];
      });
    },
    cfAny(field) { return this.cfPicked(field).length > 0; },
    cfCount(field) {
      return this.cfPicked(field).length + "/" + this.cfKeys(field).length;
    },
    cfOnly(field) { this.cfOpen = field ? { [field]: true } : {}; },
    cfEnable(field, on) {
      if (on) { this.cfOnly(field); }
      this.apply();
    },

    // Not an x-ref: a ref is page-unique, and a page can render several date groups.
    toggleDate(box) {
      box.closest(".dropdown-item").querySelectorAll("[data-date], [data-time]").forEach(function (input) {
        input.disabled = !box.checked;
        if (!box.checked) { input.value = ""; }
      });
      this.apply();
    },
    apply() {
      this.syncExtra();
      dropdownRequest(this.path, target, include, param, this.csv, this.$el);
    },
  }, mergeParts(cfDropPart(opts.bpInclude || include), groupPart()));
}

// URLSearchParams: a repeated name must send every value, which an object cannot hold.
function includedParams(include, skipName) {
  var params = new URLSearchParams();
  var els = include ? document.querySelectorAll(include) : [];
  for (var i = 0; i < els.length; i++) {
    var el = els[i];
    if (!el.name || el.disabled || el.name === skipName) { continue; }
    var type = (el.type || "").toLowerCase();
    if ((type === "checkbox" || type === "radio") && !el.checked) { continue; }
    if (el.tagName === "SELECT" && el.multiple) {
      for (var j = 0; j < el.options.length; j++) {
        if (el.options[j].selected) { params.append(el.name, el.options[j].value); }
      }
      continue;
    }
    params.append(el.name, el.value);
  }
  return params;
}

function dropdownRequest(path, target, include, param, csv, root, opts) {
  opts = opts || {};

  // In the URL, not htmx's values: a plain object cannot carry a repeated name.
  var params = includedParams(include, param);
  params.append(param, csv);
  path = path + (path.indexOf("?") === -1 ? "?" : "&") + params.toString();

  // Before the request: the offset must be read while the panel is still the scrolled one.
  var pump = keepPanelScroll(root);
  var ctx = { target: opts.target || target, swap: opts.swap || "innerHTML" };
  if (opts.select) { ctx.select = opts.select; }
  var done = window.htmx.ajax("GET", path, ctx);
  pump();
  return done;
}

function exportCsv(btn) {
  var qs = includedParams(btn.dataset.include).toString();
  btn.disabled = true;

  // With HX-Request: only an htmx request gets the table's fragment back.
  fetch(btn.dataset.url + (qs ? "&" + qs : ""), { headers: { "HX-Request": "true" } })
    .then(function (r) {
      reloadIfChallenged(r.headers.get("cf-mitigated"));
      var type = r.headers.get("Content-Type") || "";

      // Anything but a CSV is refused: an expired session answers with the login page.
      if (!r.ok || type.indexOf("text/csv") !== 0) { throw new Error("Export CSV failed: " + r.status); }
      var m = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") || "");
      return r.blob().then(function (blob) {
        var a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = m ? m[1] : "export.csv";
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 0);
      });
    })
    .finally(function () { btn.disabled = false; });
}

// hx-preserve MOVES the panel, and a moved scroll container loses its offset.
function keepPanelScroll(root) {
  var panel = root && root.querySelector(".dropdown-panel");
  var top = panel ? panel.scrollTop : 0;
  var rootId = root ? root.id : "";
  if (!top || !rootId) { return function () {}; }
  var frames = 0;
  var mine = false;
  var stopped = false;
  var onScroll = function (e) {
    if (!mine && e.target && e.target.classList
        && e.target.classList.contains("dropdown-panel")) { stopped = true; }
  };
  var pump = function () {
    if (stopped) { document.removeEventListener("scroll", onScroll, true); return; }
    var again = document.getElementById(rootId);
    again = again && again.querySelector(".dropdown-panel");
    if (again && again.scrollTop !== top) {
      mine = true;
      again.scrollTop = top;

      // The scroll event this fires is async, so the flag has to outlive this frame.
      window.requestAnimationFrame(function () { mine = false; });
    }
    if (++frames < 12) { window.requestAnimationFrame(pump); }
    else { document.removeEventListener("scroll", onScroll, true); }
  };

  // Capture phase: scroll does not bubble.
  document.addEventListener("scroll", onScroll, true);
  return pump;
}

function cfFields(opts) {
  opts = opts || {};
  var data = {};
  try {
    data = JSON.parse(document.getElementById(opts.seed).textContent) || {};
  } catch (e) {}
  var fields = data.fields || {};
  var shown = data.names || [];
  var names = shown.map(function (n) { return n.toLowerCase(); });
  var keys = Object.keys(fields);
  var owners = {};
  var all = {};

  // Newline-joined, so a query cannot match across two names.
  keys.forEach(function (k) {
    var bp = fields[k].bp || [];
    owners[k] = bp.map(function (i) { return names[i]; }).join("\n");
    all[k] = bp.length > 1 ? bp.map(function (i) { return shown[i]; }).join(", ") : "";
  });
  var already = (opts.picked || "").split(/[,-]/).filter(Boolean);
  return {
    q: "",

    // The hits are position: fixed to escape the panel's clipping, so they must follow every scroll.
    init() {
      var self = this;
      this.follow = function () { self.place(); };
      document.addEventListener("scroll", this.follow, true);
      window.addEventListener("resize", this.follow);
    },
    destroy() {
      document.removeEventListener("scroll", this.follow, true);
      window.removeEventListener("resize", this.follow);
    },

    // Twice: after the render, then a frame later, since x-show reveals on a frame of its own.
    place() {
      var self = this;
      this.$nextTick(function () {
        self.fit();
        requestAnimationFrame(function () { self.fit(); });
      });
    },
    fit() {
      if (!this.q.trim()) { return; }
      var out = this.$refs.out, input = this.$refs.input;
      out.style.minWidth = input.offsetWidth + "px";
      anchorBelow(out, input, -1);

      // Placed in the list's padding box, so the two left borders cancel out of x.
      var a = input.getBoundingClientRect(), b = out.getBoundingClientRect();
      out.classList.toggle("is-wide", b.width > a.width + 0.5);
      out.style.setProperty("--cf-in-x", (a.left - b.left) + "px");
      out.style.setProperty("--cf-in-w", (a.width - 2) + "px");
    },
    get hits() {
      var s = this.q.trim().toLowerCase();
      if (!s) { return []; }
      var out = [];
      for (var i = 0; i < keys.length; i++) {
        var k = keys[i];
        if (already.indexOf(k) !== -1 || (opts.rows && fields[k].cols_only)) { continue; }
        var at = fields[k].label.toLowerCase().indexOf(s);
        var rank = 0;
        if (at === -1) {
          rank = 1;
          at = owners[k].indexOf(s);
          if (at === -1) { continue; }
        }
        out.push({ key: k, label: fields[k].label, rank: rank, at: at, all: all[k],
                   text: fields[k].label + (fields[k].of ? " (" + fields[k].of + ")" : "") });
      }
      out.sort(function (a, b) {
        return a.rank - b.rank || a.at - b.at || a.label.localeCompare(b.label);
      });
      return out.slice(0, 5);
    },
    add(key) {
      this.q = "";
      dropdownRequest(opts.path, "#table-region", opts.include || "[name=q]",
                      opts.param, key, this.$el);
    },
  };
}

function cfDropPart(include) {
  return {
    dropField(param, key) {
      dropdownRequest(this.path, "#table-region", include, param, key, this.$el);
    },
  };
}

// A heading's box: csv names its group's keys, and a key never holds a comma.
function groupPart() {
  return {
    groupAll(csv) {
      var self = this;
      return csv.split(",").every(function (k) { return !!self.checked[k]; });
    },
    groupSet(csv, on) {
      var self = this;
      csv.split(",").forEach(function (k) { self.checked[k] = on; });
      this.apply();
    },
  };
}

function columnPicker(path, opts) {
  opts = opts || {};
  var target = opts.target || "#table-region";
  var param = opts.param || "cols";
  var include = opts.include || "[name=q]";
  var initial = {};
  try {
    initial = JSON.parse(document.getElementById(opts.seed || "column-initial").textContent || "{}");
  } catch (e) {}
  var tint = (opts.tint || "").split(",").filter(Boolean);
  var custom = (opts.custom || "").split(",").filter(Boolean);
  return mergeParts({
    open: !!opts.open,
    path: path,
    checked: initial,
    get csv() {
      var self = this;
      return Object.keys(this.checked).filter(function (k) { return self.checked[k]; }).join(",");
    },
    get filtering() {
      var self = this;
      return tint.some(function (k) { return !self.checked[k]; });
    },
    get hasCustom() {
      var self = this;
      return custom.some(function (k) { return self.checked[k]; });
    },
    apply() {
      // Swaps the table only, or the open panel goes with it; outerHTML keeps the wrapper's overflow-x.
      var done = dropdownRequest(this.path, target, include, param, this.csv, this.$el,
                                 { target: target + " .table-scroll", select: ".table-scroll",
                                   swap: "outerHTML" });

      // After the answer, or a table synced by User.sync_columns reads the columns from before.
      var controls = this.$el.closest(".table-controls");
      if (controls && controls.dataset.syncCols) {
        done.then(function () { reloadSiblingRegions(controls); });
      }
    },
  }, mergeParts(cfDropPart(opts.bpInclude || include), groupPart()));
}

// ---------------------------------------------------------------------------
// Searchable select
// ---------------------------------------------------------------------------

var _ssOpen = null;
var SS_ROWS = 8;
var SS_PICKABLE = ".ss-item:not(.is-off)";

function closeSearchPanel(panel) {
  panel.hidden = true;
  var trigger = panel.parentNode && panel.parentNode.querySelector(".ss-trigger");
  if (trigger) { trigger.setAttribute("aria-expanded", "false"); }
  if (_ssOpen === panel) { _ssOpen = null; }
}

function searchSelect(sel) {
  if (sel._searchSelect) { return; }
  sel._searchSelect = true;
  var strings = document.body.dataset;
  var findable = "search" in sel.dataset;
  var swatched = "swatch" in sel.dataset;
  var square = swatched ? '<span class="swatch" aria-hidden="true"></span>' : "";
  var wrap = document.createElement("div");
  wrap.className = swatched ? "search-select with-swatch" : "search-select";

  // Moved into a wrapper: as the root of an x-if or x-for template it needs an element around it.
  sel.parentNode.insertBefore(wrap, sel);
  wrap.appendChild(sel);
  sel.setAttribute("tabindex", "-1");
  sel.setAttribute("aria-hidden", "true");

  var trigger = document.createElement("button");
  trigger.type = "button";
  trigger.className = "ss-trigger";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  trigger.innerHTML = square + '<span class="ss-label"></span><span class="muted ss-hint"></span>' +
                      '<span class="caret" aria-hidden="true"></span>';
  if (sel.getAttribute("aria-label")) {
    trigger.setAttribute("aria-label", sel.getAttribute("aria-label"));
  }
  if (sel.id) {
    trigger.id = sel.id + "-trigger";
    var tag = document.querySelector('label[for="' + sel.id + '"]');
    if (tag) { tag.setAttribute("for", trigger.id); }
  }

  var panel = document.createElement("div");
  panel.className = "dropdown-panel ss-panel";
  panel.hidden = true;
  var search = document.createElement("div");
  search.className = "dropdown-item cf-find-search";
  var box = document.createElement("input");
  box.type = "search";
  box.className = "cf-find-input";
  box.autocomplete = "off";
  box.placeholder = strings.ssFind || "";
  box.setAttribute("aria-label", strings.ssFind || "");
  search.appendChild(box);
  var list = document.createElement("div");
  list.className = "ss-list";
  var none = document.createElement("span");
  none.className = "cf-find-none muted small";
  none.textContent = strings.ssNone || "";
  none.hidden = true;
  if (findable) { panel.appendChild(search); }
  panel.appendChild(list);
  panel.appendChild(none);
  wrap.appendChild(trigger);
  wrap.appendChild(panel);

  var label = trigger.querySelector(".ss-label");
  var hint = trigger.querySelector(".ss-hint");
  var chip = trigger.querySelector(".swatch");

  function chosen() { return sel.options[sel.selectedIndex] || null; }

  function chipClass(value) { return "swatch swatch-" + value; }

  // Only on a change, or the document-wide observer sees its own write as a new node and reacts.
  function put(el, text) {
    if (el.textContent !== text) { el.textContent = text; }
  }

  // data-icons names base.html's ss-ico-* templates, drawn before the text as the Locations table does.
  function fill(el, opt) {
    var text = opt ? opt.textContent.trim() : "";
    var icons = opt ? (opt.dataset.icons || "").trim() : "";
    if (el._filled === icons + "|" + text) { return; }
    el._filled = icons + "|" + text;
    el.textContent = "";
    icons.split(/\s+/).forEach(function (name) {
      var tpl = name && document.getElementById("ss-ico-" + name);
      if (!tpl) { return; }
      var ico = document.createElement("span");
      ico.className = "assign-ico";
      if (tpl.dataset.label) {
        ico.setAttribute("role", "img");
        ico.setAttribute("aria-label", tpl.dataset.label);
      }
      ico.appendChild(tpl.content.cloneNode(true));
      el.appendChild(ico);
    });
    el.appendChild(document.createTextNode(text));
  }

  function render() {
    var opt = chosen();
    fill(label, opt);
    put(hint, opt ? (opt.dataset.hint || "") : "");
    if (chip && chip.className !== chipClass(opt ? opt.value : "")) {
      chip.className = chipClass(opt ? opt.value : "");
    }
    trigger.classList.toggle("is-unset", !!(opt && opt.disabled));

    // aria-disabled, never disabled: a disabled button gets no mouse events in Chrome, so no hover.
    if (sel.disabled) { trigger.setAttribute("aria-disabled", "true"); }
    else { trigger.removeAttribute("aria-disabled"); }
  }

  // The row Enter picks: a marker, not focus, so typing in the search box carries on.
  var cursor = null;

  function point(row) {
    if (cursor) { cursor.classList.remove("is-cursor"); }
    cursor = row || null;
    if (!cursor) { return; }
    cursor.classList.add("is-cursor");
    var r = cursor.getBoundingClientRect(), l = list.getBoundingClientRect();
    if (r.top < l.top) { list.scrollTop -= l.top - r.top; }
    else if (r.bottom > l.bottom) { list.scrollTop += r.bottom - l.bottom; }
  }

  function draw() {
    var needle = findable ? box.value.trim().toLowerCase() : "";
    var frag = document.createDocumentFragment();
    var hits = 0;
    for (var i = 0; i < sel.options.length; i++) {
      var opt = sel.options[i];

      // A disabled option is the must-select prompt (forms.PromptSelect), never a row.
      if (opt.disabled) { continue; }
      var text = opt.textContent.trim();
      if (needle && text.toLowerCase().indexOf(needle) === -1) { continue; }
      var row = document.createElement("button");
      row.type = "button";

      // Out of the Tab order: arrows move the marker, Tab leaves the control.
      row.tabIndex = -1;
      row.className = "dropdown-item ss-item";
      if (opt.value === sel.value) { row.classList.add("is-on"); }

      // data-off: listed but not pickable (forms.OffSelect); the server refuses it too.
      if ("off" in opt.dataset) { row.classList.add("is-off"); row.setAttribute("aria-disabled", "true"); }
      row.dataset.value = opt.value;
      row.innerHTML = square + '<span class="ss-label"></span><span class="muted ss-hint"></span>';
      fill(row.querySelector(".ss-label"), opt);
      row.lastChild.textContent = opt.dataset.hint || "";
      if (swatched) { row.firstChild.className = chipClass(opt.value); }
      frag.appendChild(row);
      hits += 1;
    }
    list.textContent = "";
    list.appendChild(frag);
    none.hidden = !needle || hits > 0;
    var first = list.querySelector(SS_PICKABLE);
    point(needle ? first : list.querySelector(".ss-item.is-on") || first);
  }

  function close() { closeSearchPanel(panel); }

  function open() {
    box.value = "";
    draw();
    if (_ssOpen) { closeSearchPanel(_ssOpen); }
    panel.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    _ssOpen = panel;

    // After it is shown: anchorBelow measures, and a hidden box measures 0.
    var row = list.querySelector(".ss-item");
    list.style.maxHeight = row ? SS_ROWS * row.getBoundingClientRect().height + "px" : "";
    placeSearchPanels();
    point(cursor);
    if (findable) { box.focus(); }
  }

  function pick(value) {
    sel.value = value;
    sel.dispatchEvent(new Event("input", { bubbles: true }));
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    close();
    trigger.focus();
  }

  trigger.addEventListener("click", function () {
    if (sel.disabled) { return; }
    if (panel.hidden) { open(); } else { close(); }
  });
  box.addEventListener("input", function () { draw(); placeSearchPanels(); });
  list.addEventListener("click", function (e) {
    var row = e.target.closest(SS_PICKABLE);
    if (row) { pick(row.dataset.value); }
  });
  wrap.addEventListener("keydown", function (e) {
    if (panel.hidden) {
      if (e.key === "ArrowDown" && e.target === trigger && !sel.disabled) { e.preventDefault(); open(); }
      return;
    }
    if (e.key === "Escape") { close(); trigger.focus(); return; }

    // Default left alone: from the trigger, Tab carries on to the next control.
    if (e.key === "Tab") { close(); trigger.focus(); return; }
    if (e.key === "Enter") {
      e.preventDefault();
      if (cursor && cursor.matches(SS_PICKABLE)) { pick(cursor.dataset.value); }
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") { return; }
    e.preventDefault();
    var rows = [].slice.call(list.querySelectorAll(SS_PICKABLE));
    var next = rows[rows.indexOf(cursor) + (e.key === "ArrowUp" ? -1 : 1)];
    if (next) { point(next); }
  });

  sel.addEventListener("change", render);
  new MutationObserver(function () { render(); if (!panel.hidden) { draw(); } })
    .observe(sel, { attributes: true, attributeFilter: ["disabled"], childList: true });
  sel._ssRender = render;
  render();
}

// x-model sets option.selected, which fires no event and no mutation, so every trigger is re-read.
function syncSearchSelects() {
  document.querySelectorAll(".search-select > select").forEach(function (sel) {
    if (sel._ssRender) { sel._ssRender(); }
  });
}

function enhanceControls() {
  document.querySelectorAll("select:not([multiple])").forEach(searchSelect);
  document.querySelectorAll("input[data-date]").forEach(datePick);
  document.querySelectorAll("input[data-time]").forEach(timePick);
}

// Deferred: one pass per burst of mutations, landing after Alpine has written option.selected.
var _ssScan = 0;

function scanControls() {
  if (_ssScan) { return; }
  _ssScan = setTimeout(function () {
    _ssScan = 0;
    enhanceControls();
    syncSearchSelects();
  }, 0);
}

// Capture phase (scroll does not bubble), so this runs on every scroll: keep the closed path free.
function placeSearchPanels() {
  if (!_ssOpen) { return; }
  var trigger = _ssOpen.parentNode && _ssOpen.parentNode.querySelector(".ss-trigger");
  if (!trigger) { return; }
  // At least as wide as the trigger, wider for a longer option, up to .ss-panel's max-width.
  _ssOpen.style.minWidth = trigger.offsetWidth + "px";
  anchorBelow(_ssOpen, trigger, 4);
}
document.addEventListener("scroll", placeSearchPanels, true);
window.addEventListener("resize", placeSearchPanels);

// Delegated once, not per control: a swap detaches a panel without warning.
document.addEventListener("click", function (e) {
  if (!_ssOpen) { return; }
  var wrap = _ssOpen.parentNode;
  if (wrap && !wrap.contains(e.target)) { closeSearchPanel(_ssOpen); }
});

document.addEventListener("DOMContentLoaded", function () {
  scanControls();
  document.addEventListener("click", scanControls, true);
  document.addEventListener("change", scanControls, true);
  new MutationObserver(scanControls).observe(document.body, { childList: true, subtree: true });

  // In the swap's own task too: a deferred pass can land after htmx's settle and show the native select.
  document.body.addEventListener("htmx:afterSwap", enhanceControls);
});

// ---------------------------------------------------------------------------
// Date picker
// ---------------------------------------------------------------------------

var _dpOpen = null;

// Mirrors core.dates.MONTHS: fixed English, never the browser's locale.
var _DP_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function _dpFormat() {
  var text = document.body.dataset.dateFormat || "YYYY-MM-DD";
  var sep = text.replace(/[A-Z]/g, "").charAt(0);
  return { text: text, sep: sep, order: text.split(sep) };
}

function _dpIso(y, m, d) {
  return y + "-" + String(m).padStart(2, "0") + "-" + String(d).padStart(2, "0");
}

// Mirrors core.dates.parse: "" for an empty box, null for text that is no date.
function _dpParse(f, text) {
  text = text.trim();
  if (!text) { return ""; }
  var bits = (f.sep.trim() ? text.split(f.sep) : text.split(/\s+/)).map(function (b) { return b.trim(); });
  if (bits.length !== 3) { return null; }
  var n = {};
  for (var i = 0; i < 3; i++) {
    var p = f.order[i], b = bits[i];
    if (p === "MMM") {
      var k = _DP_MONTHS.indexOf(b.charAt(0).toUpperCase() + b.slice(1).toLowerCase());
      if (k < 0) { return null; }
      n.MM = k + 1;
      continue;
    }
    if (!(p === "YYYY" ? /^\d{4}$/ : /^\d{1,2}$/).test(b)) { return null; }
    n[p] = parseInt(b, 10);
  }

  // Date rolls a day the month lacks into the next month, which is how 31.02. is caught.
  var d = new Date(Date.UTC(n.YYYY, n.MM - 1, n.DD));
  if (d.getUTCMonth() !== n.MM - 1 || d.getUTCDate() !== n.DD) { return null; }
  return _dpIso(n.YYYY, n.MM, n.DD);
}

// Not ISO: text the server refused, shown back as typed.
function _dpShow(f, iso) {
  var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) { return iso; }
  var n = { YYYY: m[1], MM: m[2], DD: m[3], MMM: _DP_MONTHS[parseInt(m[2], 10) - 1] };
  return f.order.map(function (p) { return n[p]; }).join(f.sep);
}

function closeDatePanel() {
  if (_dpOpen) { _dpOpen.hidden = true; }
  _dpOpen = null;
}

function placeDatePanel() {
  if (_dpOpen) { anchorBelow(_dpOpen, _dpOpen._box, 4); }
}
document.addEventListener("scroll", placeDatePanel, true);
window.addEventListener("resize", placeDatePanel);
document.addEventListener("click", function (e) {
  if (_dpOpen && !_dpOpen.contains(e.target) && e.target !== _dpOpen._box) { closeDatePanel(); }
});

function datePick(input) {
  if (input._datePick) { return; }
  input._datePick = true;
  var f = _dpFormat();
  var lang = document.documentElement.lang || undefined;
  var box = document.createElement("input");
  box.type = "text";
  box.className = input.className;
  box.placeholder = f.text;
  box.autocomplete = "off";
  if (input.id) {
    box.id = input.id + "-box";
    var tag = document.querySelector('label[for="' + input.id + '"]');
    if (tag) { tag.setAttribute("for", box.id); }
  }
  var panel = document.getElementById("date-pick").content.firstElementChild.cloneNode(true);
  panel._box = box;
  var title = panel.querySelector(".dp-title");
  var grid = panel.querySelector(".dp-grid");

  // The hidden input stays what posts, always ISO, so a stored filter survives a change of format.
  input.type = "hidden";
  input.after(box, panel);
  var month = null;

  function render() {
    box.value = _dpShow(f, input.value);
    box.disabled = input.disabled;
    if (input.disabled && _dpOpen === panel) { closeDatePanel(); }
  }

  // Monday first, six rows of seven, so the panel never changes height between months.
  function draw() {
    var now = new Date();
    var today = _dpIso(now.getFullYear(), now.getMonth() + 1, now.getDate());
    title.textContent = new Intl.DateTimeFormat(lang, { month: "long", year: "numeric" }).format(month);
    var frag = document.createDocumentFragment();
    var dow = new Intl.DateTimeFormat(lang, { weekday: "short" });
    for (var i = 0; i < 7; i++) {
      var head = document.createElement("span");
      head.className = "dp-dow";

      // 2024-01-01 was a Monday.
      head.textContent = dow.format(new Date(2024, 0, 1 + i));
      frag.appendChild(head);
    }
    var lead = (month.getDay() + 6) % 7;
    for (var k = 0; k < 42; k++) {
      var d = new Date(month.getFullYear(), month.getMonth(), 1 - lead + k);
      var iso = _dpIso(d.getFullYear(), d.getMonth() + 1, d.getDate());
      var b = document.createElement("button");
      b.type = "button";
      b.className = "dp-day";
      b.dataset.iso = iso;
      b.textContent = d.getDate();
      b.classList.toggle("is-out", d.getMonth() !== month.getMonth());
      b.classList.toggle("is-today", iso === today);
      b.classList.toggle("is-on", iso === input.value);
      frag.appendChild(b);
    }
    grid.textContent = "";
    grid.appendChild(frag);
  }

  function open() {
    if (input.disabled || _dpOpen === panel) { return; }
    var m = /^(\d{4})-(\d{2})/.exec(input.value);
    var now = new Date();
    month = m ? new Date(+m[1], +m[2] - 1, 1) : new Date(now.getFullYear(), now.getMonth(), 1);
    draw();
    closeDatePanel();
    panel.hidden = false;
    _dpOpen = panel;

    // After it is shown: anchorBelow measures, and a hidden box measures 0.
    placeDatePanel();
  }

  function set(value) {
    input.value = value;
    render();
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // Text that is no date posts as typed, for the server to refuse: emptying it would lose the entry.
  function commit() {
    var iso = _dpParse(f, box.value);
    var value = iso === null ? box.value.trim() : iso;
    if (value !== input.value) { set(value); } else { render(); }
  }

  box.addEventListener("click", open);

  // Stopped: the input's own change follows, and a listener above both would hear one edit twice.
  box.addEventListener("change", function (e) { e.stopPropagation(); commit(); });

  // Enter commits first, so a form it submits posts what was typed.
  box.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); open(); return; }
    if (e.key === "Enter") { commit(); }
    if (_dpOpen === panel && (e.key === "Enter" || e.key === "Escape")) {
      e.preventDefault();
      closeDatePanel();
    }
  });

  // No focus change on a click inside, or Safari closes the panel before the click lands.
  panel.addEventListener("mousedown", function (e) { e.preventDefault(); });
  function leave(e) {
    if (_dpOpen === panel && e.relatedTarget !== box && !panel.contains(e.relatedTarget)) {
      closeDatePanel();
    }
  }
  box.addEventListener("focusout", leave);
  panel.addEventListener("focusout", leave);
  panel.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) { return; }
    if (b.classList.contains("dp-day")) {
      set(b.dataset.iso);
      closeDatePanel();
      return;
    }
    month = new Date(month.getFullYear(), month.getMonth() + (b.classList.contains("dp-prev") ? -1 : 1), 1);
    draw();
    placeDatePanel();
  });

  new MutationObserver(render).observe(input, { attributes: true, attributeFilter: ["disabled"] });
  input._dpRender = render;
  render();
}

// ---------------------------------------------------------------------------
// Time picker
// ---------------------------------------------------------------------------

function _tpPad(n) { return String(n).padStart(2, "0"); }

// "HH:MM", "" for an empty box, null for text that is no time. 2:05 PM, 2 pm and 14.05 read too.
function _tpParse(text) {
  text = text.trim();
  if (!text) { return ""; }
  var m = /^(\d{1,2})(?:[:.](\d{2}))?\s*(.*)$/.exec(text);
  if (!m) { return null; }
  var h = parseInt(m[1], 10), min = m[2] ? parseInt(m[2], 10) : 0;
  var p = m[3].trim().toLowerCase(), body = document.body.dataset;
  var pm = !!p && (p === (body.pm || "").toLowerCase() || /^p\.?(m\.?)?$/.test(p));
  var am = !!p && (p === (body.am || "").toLowerCase() || /^a\.?(m\.?)?$/.test(p));
  if (min > 59 || (p && !pm && !am) || (p ? h < 1 || h > 12 : h > 23)) { return null; }
  if (p) { h = h % 12 + (pm ? 12 : 0); }
  return _tpPad(h) + ":" + _tpPad(min);
}

function _tpShow(value) {
  var m = /^(\d{2}):(\d{2})$/.exec(value), body = document.body.dataset;
  if (!m || body.clock !== "12") { return value; }
  var h = parseInt(m[1], 10);
  return (h % 12 || 12) + ":" + m[2] + " " + (h < 12 ? body.am : body.pm);
}

// Shares the date picker's one open panel, its placing and its outside click.
function timePick(input) {
  if (input._timePick) { return; }
  input._timePick = true;
  var body = document.body.dataset;
  var twelve = body.clock === "12";
  var box = document.createElement("input");
  box.type = "text";
  box.className = input.className;
  box.placeholder = twelve ? "HH:MM " + body.am : "HH:MM";
  box.autocomplete = "off";
  if (input.id) {
    box.id = input.id + "-box";
    var tag = document.querySelector('label[for="' + input.id + '"]');
    if (tag) { tag.setAttribute("for", box.id); }
  }
  var panel = document.getElementById("time-pick").content.firstElementChild.cloneNode(true);
  panel._box = box;
  var cols = {};
  panel.querySelectorAll(".tp-col").forEach(function (c) { cols[c.dataset.part] = c; });

  // The hidden input stays what posts, always HH:MM, so a stored value survives a change of format.
  input.type = "hidden";
  input.after(box, panel);

  function fill(col, values, part) {
    values.forEach(function (v) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "dp-day";
      b.dataset.part = part;
      b.dataset.value = v[0];
      b.textContent = v[1];
      col.appendChild(b);
    });
  }
  var hours = [], minutes = [];
  for (var h = 0; h < (twelve ? 12 : 24); h++) { hours.push([h, twelve ? String(h || 12) : _tpPad(h)]); }
  for (var mi = 0; mi < 60; mi++) { minutes.push([mi, _tpPad(mi)]); }
  fill(cols.h, hours, "h");
  fill(cols.m, minutes, "m");
  if (twelve) { fill(cols.p, [[0, body.am], [1, body.pm]], "p"); }

  function parts() {
    var m = /^(\d{2}):(\d{2})$/.exec(input.value);
    return m ? { h: parseInt(m[1], 10), m: parseInt(m[2], 10) } : null;
  }

  function render() {
    box.value = _tpShow(input.value);
    box.disabled = input.disabled;
    if (input.disabled && _dpOpen === panel) { closeDatePanel(); }
  }

  function mark() {
    var p = parts();
    panel.querySelectorAll(".dp-day").forEach(function (b) {
      var v = parseInt(b.dataset.value, 10), part = b.dataset.part;
      var now = !p ? null : part === "h" ? (twelve ? p.h % 12 : p.h) : part === "m" ? p.m : (p.h < 12 ? 0 : 1);
      b.classList.toggle("is-on", v === now);
    });
  }

  // The fade sits only on a side with more to scroll to.
  function edges(col) {
    col.classList.toggle("can-up", col.scrollTop > 0);
    col.classList.toggle("can-down", col.scrollTop + col.clientHeight < col.scrollHeight - 1);
  }
  Object.keys(cols).forEach(function (k) {
    cols[k].addEventListener("scroll", function () { edges(cols[k]); });
  });

  // offsetTop counts from the fixed panel, so the column's own offset comes off first.
  function center() {
    Object.keys(cols).forEach(function (k) {
      var on = cols[k].querySelector(".is-on");
      cols[k].scrollTop = on ? on.offsetTop - cols[k].offsetTop - (cols[k].clientHeight - on.offsetHeight) / 2 : 0;
      edges(cols[k]);
    });
  }

  function open() {
    if (input.disabled || _dpOpen === panel) { return; }
    render();
    mark();
    closeDatePanel();
    panel.hidden = false;
    _dpOpen = panel;
    placeDatePanel();
    center();
  }

  function set(value) {
    input.value = value;
    render();
    mark();
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // Text that is no time puts back what was there: neither a filter nor a schedule can use it.
  function commit() {
    var value = _tpParse(box.value);
    if (value !== null && value !== input.value) { set(value); } else { render(); }
  }

  box.addEventListener("click", open);

  // Stopped: the input's own change follows, and a listener above both would hear one edit twice.
  box.addEventListener("change", function (e) { e.stopPropagation(); commit(); });
  box.addEventListener("keydown", function (e) {
    if (e.key === "ArrowDown") { e.preventDefault(); open(); return; }
    if (e.key === "Enter") { commit(); }
    if (_dpOpen === panel && (e.key === "Enter" || e.key === "Escape")) {
      e.preventDefault();
      closeDatePanel();
    }
  });
  panel.addEventListener("mousedown", function (e) { e.preventDefault(); });
  function leave(e) {
    if (_dpOpen === panel && e.relatedTarget !== box && !panel.contains(e.relatedTarget)) {
      closeDatePanel();
    }
  }
  box.addEventListener("focusout", leave);
  panel.addEventListener("focusout", leave);

  // A minute is the last pick, so it closes the panel; an hour or AM/PM keeps it open for the rest.
  panel.addEventListener("click", function (e) {
    var b = e.target.closest(".dp-day");
    if (!b) { return; }
    var p = parts() || { h: 0, m: 0 };
    var v = parseInt(b.dataset.value, 10);
    if (b.dataset.part === "h") { p.h = twelve ? v + (p.h >= 12 ? 12 : 0) : v; }
    else if (b.dataset.part === "m") { p.m = v; }
    else { p.h = p.h % 12 + v * 12; }
    set(_tpPad(p.h) + ":" + _tpPad(p.m));
    if (b.dataset.part === "m") { closeDatePanel(); }
  });

  new MutationObserver(render).observe(input, { attributes: true, attributeFilter: ["disabled"] });
  input._tpRender = render;
  render();
}

// ---------------------------------------------------------------------------
// Small components
// ---------------------------------------------------------------------------

function bulkEdit() {
  return {
    // Empty on purpose: Alpine tracks reads of keys not there yet, so :disabled="!pick.x" still updates.
    pick: {},
    targetType: "location",
    locationId: "",
    userId: "",

    // From @change, never x-model, which writes back to the DOM and can move a control the user set.
    cfValue: {},
    get anyPicked() {
      var p = this.pick;
      return Object.keys(p).some(function (k) { return !!p[k]; });
    },

    // As in the Assign dialog: only a user or a non-warehouse location holds a due date.
    get dueShown() {
      if (this.targetType === "user") { return true; }
      var opt = this.locationId &&
        this.$root.querySelector('select[name="assigned_location"] option[value="' + this.locationId + '"]');
      return !!(opt && opt.dataset.site);
    },
    refuseEmpty(e) {
      if (!this.anyPicked) { e.preventDefault(); }
    },
  };
}

// The open tab rides in the address bar, so F5 and Back land on it.
function tabbed(tab, extra) {
  return mergeParts({
    tab: tab,
    init() {
      this.$watch("tab", function (t) { history.replaceState(null, "", "?tab=" + t); });
    },

    // With unsaved changes, another tab asks first, as a link away does.
    go(t) {
      if (t === this.tab) { return; }
      if (_guardIsDirty()) { openUnsaved("?tab=" + t); return; }
      this.tab = t;
    },
  }, extra || {});
}

function emailSend() {
  return {
    toAll: false,
    busy: false,
    sent() {
      this.busy = false;
      this.send = "";
    },
  };
}

function specForm(id) {
  return {
    f: {},
    invalid: false,
    init() {
      var spec = document.getElementById(id);
      this.f = spec ? JSON.parse(spec.textContent) : {};
    },
  };
}

// A tick later: removing the form inside submit can cancel the post.
function closeModalSoon(el) {
  var overlay = el.closest(".modal-overlay");
  if (overlay) { setTimeout(function () { overlay.remove(); }, 0); }
}

function dragTarget() {
  return {
    over: false,

    // dragenter and dragleave fire for every child crossed: only a leave balancing every enter counts.
    depth: 0,
    hasFiles(e) {
      var t = e.dataTransfer && e.dataTransfer.types;
      return !!t && Array.prototype.indexOf.call(t, "Files") >= 0;
    },
    dragIn(e) {
      if (!this.hasFiles(e)) { return; }
      this.depth += 1;
      this.over = true;
    },
    dragOut() {
      this.depth = Math.max(0, this.depth - 1);
      if (!this.depth) { this.over = false; }
    },
    dragDone() {
      this.depth = 0;
      this.over = false;
    },
  };
}

// reset() fires no input event, so state an x-model holds is put back from extra by hand.
function formPopup(extra) {
  return {
    open: false,
    ...extra,
    show() {
      this.$root.reset();
      Object.assign(this, extra);
      this.open = true;

      // x-show reveals on the next frame.
      this.$nextTick(() => requestAnimationFrame(() => { if (this.$refs.n) { this.$refs.n.select(); } }));
    },
  };
}

function invoiceForm(type, assign) {
  return { type: type || "purchase", assign: assign || "location" };
}

function invoiceAdd(kind) {
  return {
    kind: kind || "new",
    init() {
      this.$watch("kind", (k) => { rememberParam("kind", k === "new" ? "" : k); });
    },
  };
}

// Its own scope: the pager swaps this region, and $root is then exactly the form holding the boxes.
function pickAll() {
  return {
    boxes() { return Array.from(this.$root.querySelectorAll(".sel-box")); },
    head() { return this.$root.querySelector(".sel-all"); },
    toggleAll(on) { this.boxes().forEach(function (cb) { cb.checked = on; }); },

    // Its + is type="button", or as the form's default submit, Enter would post row 1 alone.
    only(id) {
      var form = this.$root;
      submitOnly(form, [id], function () { form.requestSubmit(); });
    },
    syncHead() {
      var b = this.boxes();
      var h = this.head();
      if (h) { h.checked = b.length > 0 && b.every(function (cb) { return cb.checked; }); }
    },
  };
}

// ---------------------------------------------------------------------------
// QR codes
// ---------------------------------------------------------------------------

// Shorter than accounts.qr_login.LIFETIME, so the code on screen always still works.
var QR_EVERY = 10000;

// Each code signs a phone in as this user, so one is fetched only while the popup is open.
function phoneQr() {
  var timer = 0;
  return {
    open: false,
    show() {
      var self = this;
      this.open = true;
      this.load();
      clearInterval(timer);
      timer = setInterval(function () { self.load(); }, QR_EVERY);
    },
    hide() {
      this.open = false;
      clearInterval(timer);
      this.$refs.code.textContent = "";
    },
    load() {
      htmx.ajax("GET", this.$root.dataset.url, { target: this.$refs.code, swap: "innerHTML" });
    },
  };
}

// Frames are scaled to this edge first: a full 4K frame would take longer than SCAN_EVERY to read.
var SCAN_EDGE = 720;
var SCAN_EVERY = 150;

function qrScan() {
  // The stream lives in the closure: behind Alpine's proxy, getTracks() throws "Illegal invocation".
  var stream = null;
  var timer = 0;

  // Each code posts once per opening: a label held still is read on every frame.
  var seen = {};
  return {
    open: false,
    error: "",
    busy: false,
    init() {
      var self = this;
      document.addEventListener("visibilitychange", function () {
        if (document.hidden) { self.stop(); }
      });
    },
    say(key) { this.error = this.$root.dataset[key] || ""; },
    start() {
      var self = this;
      this.error = "";
      seen = {};

      // navigator.mediaDevices exists only in a secure context (https or localhost).
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.jsQR) {
        this.say("noCamera");
        return;
      }
      this.open = true;
      navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false })
        .then(function (s) {
          // Closed again while the permission prompt was still up.
          if (!self.open) { s.getTracks().forEach(function (t) { t.stop(); }); return; }
          stream = s;
          var v = self.$refs.video;
          v.srcObject = s;
          v.play().catch(function () {});
          self.tick();
        })
        .catch(function () { self.stop(); self.say("denied"); });
    },
    stop() {
      this.open = false;
      clearTimeout(timer);
      if (stream) { stream.getTracks().forEach(function (t) { t.stop(); }); }
      stream = null;
      this.$refs.video.srcObject = null;
    },
    tick() {
      var self = this;
      timer = setTimeout(function () { self.read(); }, SCAN_EVERY);
    },
    read() {
      if (!this.open) { return; }
      var v = this.$refs.video;
      if (!this.busy && v.videoWidth) {
        var k = Math.min(1, SCAN_EDGE / Math.max(v.videoWidth, v.videoHeight));
        var w = Math.round(v.videoWidth * k), h = Math.round(v.videoHeight * k);
        var c = this.$refs.canvas;
        c.width = w;
        c.height = h;
        var ctx = c.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(v, 0, 0, w, h);
        var hit = window.jsQR(ctx.getImageData(0, 0, w, h).data, w, h,
                              { inversionAttempts: "dontInvert" });
        if (hit && hit.data) { this.found(hit.data); }
      }
      this.tick();
    },
    found(code) {
      if (seen[code]) { return; }
      seen[code] = true;
      if (navigator.vibrate) { navigator.vibrate(60); }
      this.$refs.form.querySelector("[name=code]").value = code;
      this.busy = true;
      this.$refs.form.requestSubmit();
    },
    sent() {
      this.busy = false;
      this.$refs.form.querySelector("[name=code]").value = "";
      if (this.open && document.querySelector("#phone-region [data-ask]")) { this.stop(); }
    },
    // Clears without an event, so the find box's trigger must not use "changed": retyping the same ID would be dropped.
    picked() {
      this.$refs.find.value = "";
      this.$refs.found.textContent = "";
    },
  };
}

// ---------------------------------------------------------------------------
// Inputs
// ---------------------------------------------------------------------------

document.addEventListener("change", function (e) {
  var el = e.target;
  if (el && el.matches && el.matches("select[data-prompt]")) {
    el.classList.toggle("is-unset", !el.value);
  }
});

// Capture phase, so a data-autosubmit posts the padded value.
document.addEventListener("change", function (e) {
  var el = e.target;
  if (!el || !el.matches || !el.matches("input[data-price]") || el.value === "") { return; }
  var n = (String(el.step).split(".")[1] || "").length;
  var parts = el.value.split(".");
  var frac = parts[1] || "";

  // Only ever pads: rounding is the server's half-up, which float toFixed would disagree with.
  if (frac.length > n) { return; }
  var padded = n ? parts[0] + "." + frac + "0".repeat(n - frac.length) : parts[0];
  if (padded !== el.value) {
    el.value = padded;
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }
}, true);

// ---------------------------------------------------------------------------
// Uploads
// ---------------------------------------------------------------------------

// Sits outside tableTools, so that scope's $root is the div holding every .sel-box.
function galleryPage() {
  var rules = { max_files: 20, max_bytes: 52428800, allowed: [], not_image_msg: "", too_big_msg: "", too_many_msg: "" };
  try { rules = JSON.parse(document.getElementById("gallery-rules").textContent) || rules; } catch (e) {}
  return mergeParts(dragTarget(), {
    busy: false,
    pct: 0,
    viewing: false,

    // The lightbox reads state only: querySelectorAll in a binding is not reactive. sync() refreshes it.
    item: { full: "", download: "", name: "" },
    count: 0,
    src: "",
    loading: false,
    index: 0,
    depth: 0,
    rules: rules,

    // From the document, not $refs: the "+" card sits in the nested tableTools scope.
    form() { return document.querySelector(".gal-form"); },
    input() { return document.querySelector(".gal-input"); },

    // ---------------------------------------------------------------------------
    // The wall
    // ---------------------------------------------------------------------------

    // Read from the DOM, never a json_script: an upload swaps the wall.
    items() {
      return Array.prototype.map.call(
        document.querySelectorAll(".gal-tile[data-full]"),
        function (el) {
          return { full: el.dataset.full, download: el.dataset.download, name: el.dataset.name };
        });
    },
    sync() {
      var all = this.items();
      this.count = all.length;

      // Never undefined: the lightbox is x-show, so its bindings evaluate even while it is hidden.
      this.item = all[this.index] || { full: "", download: "", name: "" };
      return all;
    },
    init() { this.sync(); },
    open(i) {
      this.index = i;
      this.viewing = true;
      this.load();
    },
    close() { this.viewing = false; this.loading = false; this.src = ""; },

    // A cached image can finish before Alpine binds the load handler, so complete is checked too.
    load() {
      this.sync();
      this.loading = true;
      this.src = this.item.full;
      this.$nextTick(function () {
        var el = document.querySelector(".lb-stage img");
        if (el && el.complete && el.naturalWidth) { this.loading = false; }
      }.bind(this));
    },
    loaded() { this.loading = false; },

    // Guarded on viewing: the arrow keys are bound to the window.
    step(by) {
      var all = this.sync();
      if (!this.viewing || all.length < 2) { return; }
      this.index = (this.index + by + all.length) % all.length;
      this.load();
    },
    next() { this.step(1); },
    prev() { this.step(-1); },
    dropped(e) {
      this.dragDone();
      this.send(e.dataTransfer && e.dataTransfer.files);
    },
    pick() { this.input().click(); },
    picked() { this.send(this.input().files); },
    ext(name) {
      var i = name.lastIndexOf(".");
      return i < 0 ? "" : name.slice(i).toLowerCase();
    },
    why(file, index) {
      // Same order as core.gallery.rejection, so a file refused here is refused there too.
      var e = this.ext(file.name);
      if (this.rules.allowed.indexOf(e) < 0) {
        return this.rules.not_image_msg.replace("{name}", file.name);
      }
      if (file.size > this.rules.max_bytes) {
        return this.rules.too_big_msg.replace("{name}", file.name);
      }
      if (index >= this.rules.max_files) {
        return this.rules.too_many_msg;
      }
      return null;
    },
    send(list) {
      var files = Array.prototype.slice.call(list || []);
      var keep = [], rejects = [];
      var self = this;
      files.forEach(function (f) {
        var why = self.why(f, keep.length);
        if (why) { rejects.push(why); } else { keep.push(f); }
      });
      flashRejects(rejects);
      if (!keep.length) { this.input().value = ""; return; }
      var dt = new DataTransfer();
      keep.forEach(function (f) { dt.items.add(f); });
      this.input().files = dt.files;

      // Raised here too: on a big batch the first progress event is a moment away.
      this.busy = true;
      this.pct = 0;
      this.form().requestSubmit();
    },
    onProgress(e) {
      this.busy = true;
      var d = e.detail || {};
      this.pct = d.lengthComputable && d.total ? Math.round((d.loaded / d.total) * 100) : 0;
    },
    done() {
      this.busy = false;
      this.pct = 0;
      this.input().value = "";
      this.sync();
    },
  });
}

function fileDrop() {
  var rules = { max_files: 20, max_bytes: 52428800, blocked: [], blocked_msg: "", too_big_msg: "", too_many_msg: "" };
  try { rules = JSON.parse(document.getElementById("drop-rules").textContent) || rules; } catch (e) {}
  return mergeParts(dragTarget(), {
    busy: false,
    pct: 0,
    note: "",
    rules: rules,
    ext(name) {
      var i = name.lastIndexOf(".");
      return i < 0 ? "" : name.slice(i).toLowerCase();
    },
    why(file, index) {
      // Same order as core.attachments.rejection, so a file refused here is refused there too.
      var e = this.ext(file.name);
      if (this.rules.blocked.indexOf(e) >= 0) {
        return this.rules.blocked_msg.replace("{name}", file.name);
      }
      if (file.size > this.rules.max_bytes) {
        return this.rules.too_big_msg.replace("{name}", file.name);
      }
      if (index >= this.rules.max_files) {
        return this.rules.too_many_msg;
      }
      return null;
    },

    // The store, never the input: the OS picker replaces input.files, losing everything staged.
    files: [],
    sync() {
      var dt = new DataTransfer();
      this.files.forEach(function (f) { dt.items.add(f); });
      this.$refs.input.files = dt.files;
    },
    rows() {
      var self = this;
      return this.files.map(function (f) {
        return { name: f.name, size: self.sizeText(f.size), icon: self.iconFor(f.name) };
      });
    },
    iconFor(name) {
      return this.rules.icons[this.ext(name)] || this.rules.default_icon;
    },
    paintIcon(el, stem) {
      var tpl = document.getElementById("fi-" + stem);
      el.innerHTML = tpl ? tpl.innerHTML : "";
    },

    // Mirrors Django's filesizeformat, rounding included, so a row keeps its size on upload.
    sizeText(n) {
      if (n < 1024) { return n + " bytes"; }
      var units = ["KB", "MB", "GB", "TB"], i = -1, v = n;
      do { v /= 1024; i += 1; } while (v >= 1024 && i < units.length - 1);
      return v.toFixed(1) + " " + units[i];
    },
    stage(list) {
      var rejects = [];
      var self = this;
      Array.prototype.slice.call(list || []).forEach(function (f) {
        // The same file twice is a no-op, or the server would store two identical attachments.
        var already = self.files.some(function (h) {
          return h.name === f.name && h.size === f.size && h.lastModified === f.lastModified;
        });
        if (already) { return; }
        var why = self.why(f, self.files.length);
        if (why) { rejects.push(why); } else { self.files.push(f); }
      });
      this.sync();
      flashRejects(rejects);
    },
    remove(i) {
      this.files.splice(i, 1);
      this.sync();
    },
    dropped(e) {
      this.dragDone();
      this.stage(e.dataTransfer && e.dataTransfer.files);
    },
    picked() {
      // Read the dialog's selection first: sync() is about to overwrite input.files.
      this.stage(Array.prototype.slice.call(this.$refs.input.files || []));
    },
    start() {
      this.busy = true;
      this.pct = 0;
    },
    onProgress(e) {
      this.busy = true;
      var d = e.detail || {};
      this.pct = d.lengthComputable && d.total ? Math.round((d.loaded / d.total) * 100) : 0;
    },
    done() {
      this.busy = false;
      this.pct = 0;
      this.files = [];
      this.note = "";
      this.$refs.input.value = "";
    },
  });
}

function csvDrop() {
  return mergeParts(dragTarget(), {
    name: "",
    busy: false,
    armed: false,
    take(list) {
      var f = list && list[0];
      if (!f) { return; }
      var dt = new DataTransfer();
      dt.items.add(f);
      this.$refs.file.files = dt.files;
      this.name = f.name;

      // A new file disarms the update slider, or it would import a file nobody counted.
      this.armed = false;
    },
    dropped(e) {
      this.dragDone();
      this.take(e.dataTransfer && e.dataTransfer.files);
    },
  });
}

// mixed: Edit multiple's rows have different pictures, which stay until one is chosen or removed.
function imageField(thumbUrl, fullUrl, editable, mixed) {
  return {
    editable: editable !== false,
    hadInitial: !!(thumbUrl || fullUrl || mixed),
    mixed: !!mixed,
    preview: thumbUrl || "",
    full: fullUrl || thumbUrl || "",
    cleared: false,  // ClearableFileInput's "image-clear" flag
    modalOpen: false,
    dragOver: false,
    curUrl: "",
    stagedUrl: "",
    stagedFile: null,
    _snapFile: null,
    inherited: false,
    _own: false,
    inherit(d) {
      if (!this.editable || this.hadInitial || this._own) return;
      this.preview = (d && d.thumb) || "";
      this.full = (d && d.full) || this.preview;
      this.inherited = !!this.preview;
      this.cleared = false;
    },
    open() {
      if (!this.editable) return;
      this.curUrl = this.full;
      this.stagedUrl = "";
      this.stagedFile = null;
      this.dragOver = false;
      this._snapFile = (this.$refs.file && this.$refs.file.files[0]) || null;
      this.modalOpen = true;
    },
    onFiles(list) {
      var f = list && list[0];
      if (!f) return;
      this.stagedFile = f;
      this.stagedUrl = URL.createObjectURL(f);
    },
    onDrop(e) {
      this.dragOver = false;
      this.onFiles(e.dataTransfer && e.dataTransfer.files);
    },
    _setInput(file) {
      var dt = new DataTransfer();
      if (file) { dt.items.add(file); }
      this.$refs.file.files = dt.files;
    },
    removeNow() {
      this.stagedFile = null;
      this.stagedUrl = "";

      // Cleared too, or Cancel on a later open would restore the file this just removed.
      this._snapFile = null;
      this._setInput(null);
      this.preview = "";
      this.full = "";

      // An inherited picture needs the clear flag too, or Item.save puts the blueprint's picture back.
      this.cleared = this.hadInitial || this.inherited;
      this.inherited = false;
      this.mixed = false;
      this._own = true;
      this.modalOpen = false;
    },
    apply() {
      if (this.stagedFile) {
        this._setInput(this.stagedFile);
        this.preview = this.stagedUrl;
        this.full = this.stagedUrl;
        this.cleared = false;
        this.inherited = false;
        this.mixed = false;
        this._own = true;
      }
      this.modalOpen = false;
    },
    cancel() {
      // The OS file dialog may have written to the input already, so restore its pre-open state.
      this._setInput(this._snapFile);
      this.modalOpen = false;
    },
  };
}

// The same editor with no form behind it: Save and Remove post straight away, Cancel closes it.
function defaultThumbnail(thumbUrl, fullUrl) {
  return mergeParts(imageField(thumbUrl, fullUrl, true), {
    init() { this.open(); },
    apply() {
      if (!this.stagedFile) { this.cancel(); return; }
      this._setInput(this.stagedFile);
      this.$refs.form.requestSubmit();
    },
    removeNow() {
      this._setInput(null);
      this.$refs.clear.checked = true;
      this.$refs.form.requestSubmit();
    },
    cancel() { this.$refs.form.closest(".modal-overlay").remove(); },
  });
}

// ---------------------------------------------------------------------------
// Schedule
// ---------------------------------------------------------------------------

// The popup edits the form's own inputs, so Cancel puts back what they held when it opened.
function scheduleField(prefix) {
  var all = JSON.parse(document.getElementById("schedules-data").textContent);
  var s = all[prefix];
  return {
    modalOpen: false,
    repeat: s.repeat,
    days: s.days,
    n: s.n,
    unit: s.unit,
    time: s.time,
    _snap: null,
    get summary() {
      var t = all.text;
      var text = pluralPick(t.every.days, 1);
      if (this.repeat === "every") {
        var n = parseInt(this.n, 10) || 1;
        text = pluralPick(t.every[this.unit] || t.every.days, n).replace("%(n)s", n);
      } else if (this.days.length < 7) {
        var names = this.days.slice().sort(function (a, b) { return a - b; })
          .map(function (d) { return t.days[d]; });
        text = t.on.replace("%(days)s", names.join(", "));
      }
      return text.replace("%(time)s", this.time || "");
    },
    edit() {
      this._snap = { repeat: this.repeat, days: this.days.slice(), n: this.n, unit: this.unit,
                     time: this.time };
      this.modalOpen = true;
    },
    save() { this.modalOpen = false; },
    cancel() {
      var snap = this._snap;
      this.repeat = snap.repeat;
      this.days = snap.days;
      this.n = snap.n;
      this.unit = snap.unit;
      this.time = snap.time;
      this.modalOpen = false;

      // x-model writes the restored time into the hidden input with no event, so its box is re-read.
      this.$nextTick(function () {
        document.querySelectorAll("input[data-time]").forEach(function (i) { if (i._tpRender) { i._tpRender(); } });
      });
    },
  };
}

// ---------------------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------------------

// Plain JS, not Alpine: the toasts also arrive out-of-band, where Alpine's init never runs.
function armToasts() {
  var list = document.querySelectorAll(".toast-auto:not(.is-armed)");
  for (var i = 0; i < list.length; i++) {
    (function (t) {
      t.classList.add("is-armed");
      requestAnimationFrame(function () { t.classList.replace("toast-hidden", "toast-shown"); });
      setTimeout(function () {
        t.classList.replace("toast-shown", "toast-hidden");
        setTimeout(function () { t.remove(); }, 400);
      }, 5000);
    })(list[i]);
  }
}
document.addEventListener("DOMContentLoaded", armToasts);
document.body.addEventListener("htmx:afterSwap", armToasts);
document.body.addEventListener("htmx:oobAfterSwap", armToasts);

// ---------------------------------------------------------------------------
// Anchoring
// ---------------------------------------------------------------------------

// Call it after the box is shown: a display: none box measures 0 and pins to the left edge.
function anchorBelow(box, el, gap) {
  var r = el.getBoundingClientRect();
  var w = box.offsetWidth, h = box.offsetHeight;
  gap = gap === undefined ? 8 : gap;
  var x = r.left, y = r.bottom + gap;
  if (x + w > window.innerWidth - 8) { x = window.innerWidth - w - 8; }
  if (y + h > window.innerHeight - 8) { y = r.top - h - gap; }
  box.style.left = Math.max(8, x) + "px";
  box.style.top = Math.max(8, y) + "px";
}

// ---------------------------------------------------------------------------
// Row pick
// ---------------------------------------------------------------------------

var pickBase = "";

// In the address bar too, or coming Back to the page loses it: the view reads it from the query.
function rememberParam(name, value) {
  var url = new URL(window.location.href);
  if (value) { url.searchParams.set(name, value); } else { url.searchParams.delete(name); }
  history.replaceState(history.state, "", url.pathname + url.search + url.hash);
}

// A pick fires "pick" on its row, which brings Available back if Added was showing.
function assemblyItems(view) {
  return {
    view: view || "available",
    init() {
      this.$watch("view", (v) => { rememberParam("view", v === "available" ? "" : v); });
    },
  };
}

// A row's hx-get fires on "pick", never on its click, so this decides whether it fetches at all.
function pickRow(tr) {
  // Dropping the query IS the clear: the row's own hx-get carries ?blueprint=<id>.
  var get = tr.getAttribute("hx-get") || "";
  pickBase = get.split("?")[0];
  if (tr.classList.contains("row-picked")) {
    clearPick();
    return;
  }
  var body = tr.parentNode;
  for (var i = 0; i < body.rows.length; i++) { body.rows[i].classList.remove("row-picked"); }
  tr.classList.add("row-picked");
  rememberParam("pick", new URL(get, window.location.href).searchParams.get("blueprint"));
  if (window.htmx) { window.htmx.trigger(tr, "pick"); }
}

// Read at submit time: a pick swaps only #add-results, so a value rendered into this form is stale.
function stampPick(form) {
  var bp = document.getElementById("pick-blueprint");
  form.querySelector("[name=pick]").value = bp ? bp.value : "";
}

// Re-fetched, not hidden: "nothing picked" is server-rendered, and the fetch resets #pick-blueprint.
function clearPick() {
  var region = document.getElementById("checklist-region");
  if (!region) { return; }
  var rows = region.querySelectorAll("tr.row-picked");
  if (!rows.length) { return; }
  for (var i = 0; i < rows.length; i++) { rows[i].classList.remove("row-picked"); }
  rememberParam("pick", "");

  // The server may have painted the row picked (?pick= after an Add), so pickRow never ran.
  if (!pickBase) { pickBase = (rows[0].getAttribute("hx-get") || "").split("?")[0]; }
  if (pickBase && window.htmx) {
    window.htmx.ajax("GET", pickBase, { target: "#add-results", swap: "innerHTML" });
  }
}

document.addEventListener("click", function (e) {
  if (!document.getElementById("add-results")) { return; }
  var t = e.target;
  if (!t || !t.closest) { return; }

  // Not the Added items remove or its dialog: those post the pick back (stampPick).
  if (t.closest("#add-results, #items-switch, #table-region .pick-form, [form=members-form], #row-delete-modal")) { return; }
  if (t.closest("#checklist-region")
      && t.closest("tr.row-link, a, button, input, select, label, .dropdown")) { return; }
  clearPick();
});

// ---------------------------------------------------------------------------
// Row delete
// ---------------------------------------------------------------------------

// Forms is core.plurals' one sentence per plural category, picked in the page's language.
function pluralPick(forms, n) {
  var form = forms[new Intl.PluralRules(document.documentElement.lang || "en").select(Number(n))];
  return form === undefined ? forms.other : form;
}

// A count_forms question, as its JSON text, with {n} filled in.
function countSentence(json, n) {
  return pluralPick(JSON.parse(json), n).split("{n}").join(n);
}

// Not named openRowDelete: that is tableTools' own method.
function confirmRowDelete(url, question, name, go, goClass) {
  var modal = document.getElementById("row-delete-modal");
  if (!modal) { return; }
  _heldRemove = null;
  modal.querySelector("#row-delete-form").action = url;
  var btn = modal.querySelector("#row-delete-go");

  // The action is the heading and the confirm button both; the question goes under it.
  var label = go || btn.dataset.label;
  modal.querySelector("#row-delete-title").textContent = label;
  // split/join, not replace: replace() reads "$&" in a name as a pattern.
  modal.querySelector("#row-delete-sub").textContent = question.split("{name}").join(name || "");
  fillModalList(modal.querySelector("#row-delete-list"), []);
  btn.textContent = label;
  btn.className = "btn " + (goClass || "danger");
  showPlace(false);
  modal.style.display = "flex";
}

// Shown back on its default each time: the last pick must not carry over to the next Create.
function showPlace(on) {
  var row = document.getElementById("row-delete-place");
  if (!row) { return; }
  row.style.display = on ? "" : "none";
  if (!on) { return; }
  Array.prototype.forEach.call(row.querySelector("select").options, function (o) {
    o.selected = o.defaultSelected;
  });
  syncSearchSelects();
}

function closeRowDeleteModal() {
  var modal = document.getElementById("row-delete-modal");
  if (modal) { modal.style.display = "none"; }
  _heldRemove = null;
}

var _heldRemove = null;
var _heldSel = [];

// The entry list is built inside send(), so the user's own ticks are back before anything repaints.
function submitOnly(form, values, send) {
  var boxes = Array.from(form.querySelectorAll(".sel-box"));
  var was = boxes.map(function (cb) { return cb.checked; });
  boxes.forEach(function (cb) { cb.checked = values.indexOf(cb.value) !== -1; });
  send();
  boxes.forEach(function (cb, i) { cb.checked = was[i]; });
}

function holdRemove(e, form) {
  var ticked = Array.from(form.querySelectorAll(".sel-box:checked"));
  if (!ticked.length) { return; }
  e.preventDefault();
  var d = form.dataset;
  var names = ticked.map(function (cb) { return cb.dataset.name || ""; });
  if (names.length === 1) {
    confirmRowDelete(form.action, d.askOne, names[0], d.go, d.goClass);
  } else {
    confirmRowDelete(form.action, countSentence(d.askMany, names.length), "", d.go, d.goClass);
    fillModalList(document.getElementById("row-delete-list"), names);
  }
  _heldRemove = form;
  _heldSel = ticked.map(function (cb) { return cb.value; });
}

// The amount is confirmed together with the location Create pending items will put its stock in.
function holdCreate(e, form) {
  var n = form.querySelector("[name=qty]").value.trim();
  if (!n) { return; }
  e.preventDefault();
  var d = form.dataset;
  var ask = d.askMany ? countSentence(d.askMany, n) : d.askOne.split("{n}").join(n);
  confirmRowDelete(form.action, ask, d.name, d.go, "primary");
  showPlace(true);
  _heldRemove = form;
  _heldSel = [];
}

// One is named in the sentence; two or more are listed, and .modal-list scrolls past five.
function popupNames(names) {
  return names.length > 1 ? names : [];
}

function fillModalList(ul, names) {
  ul.textContent = "";
  popupNames(names).forEach(function (n) {
    var li = document.createElement("li");
    li.textContent = n;
    ul.appendChild(li);
  });
  ul.hidden = !ul.children.length;
}

function rowDeleteSubmit(e) {
  if (!_heldRemove) { return; }
  e.preventDefault();
  var form = _heldRemove;
  var sel = _heldSel;
  var place = document.getElementById("row-delete-location");
  var into = form.querySelector("[name=warehouse_location]");
  if (place && into) { into.value = place.value; }
  closeRowDeleteModal();

  // submit(), not requestSubmit(): it fires no submit event, which would only hold it again.
  submitOnly(form, sel, function () { form.submit(); });
}

document.addEventListener("click", function (e) {
  var btn = e.target.closest && e.target.closest("[data-row-delete]");
  if (btn) { confirmRowDelete(btn.dataset.url, btn.dataset.question, btn.dataset.name, btn.dataset.go, btn.dataset.goClass); }
});

// The pick is stamped first: holdRemove may post the form later, from the dialog.
document.addEventListener("submit", function (e) {
  var form = e.target;
  if (form.id === "row-delete-form") { rowDeleteSubmit(e); return; }
  if (form.hasAttribute("data-stamp-pick")) { stampPick(form); }
  if (form.dataset.hold === "remove") { holdRemove(e, form); }
  if (form.dataset.hold === "create") { holdCreate(e, form); }
});

// ---------------------------------------------------------------------------
// Slide confirm
// ---------------------------------------------------------------------------

function armSlide(seed) {
  // Greyed, never hidden: if the row moved, the click that armed this could land on Cancel.
  document.getElementById(seed + "-arm").classList.add("is-off");
  document.getElementById(seed + "-confirm").hidden = false;
}

// Runs on every open AND every close, or a dialog cancelled while armed reopens armed.
function resetSlide(seed) {
  var slider = document.getElementById(seed + "-slider");
  if (slider) { slider.disabled = false; slider.value = 0; slideConfirm(slider); }
  var box = document.getElementById(seed + "-confirm");
  if (box) { box.hidden = true; }
  var arm = document.getElementById(seed + "-arm");
  if (arm) { arm.classList.remove("is-off"); }
}

function slideConfirm(el) {
  var pct = Number(el.value);
  el.parentNode.style.setProperty("--slide", String(pct));

  // Disabled once it submits: back to 99 and on to 100 would submit twice, and htmx queues the second.
  if (pct >= 100 && !el.disabled) {
    el.disabled = true;
    el.form.requestSubmit();
  }
}

function slideRelease(el) {
  if (Number(el.value) < 100) {
    el.value = 0;
    slideConfirm(el);
  }
}

document.addEventListener("input", function (e) {
  if (e.target.matches && e.target.matches(".slide-confirm-range")) { slideConfirm(e.target); }
});

// Four ways to let go: a drag released outside the window fires only the focus loss.
["change", "pointerup", "pointercancel", "focusout"].forEach(function (type) {
  document.addEventListener(type, function (e) {
    if (e.target.matches && e.target.matches(".slide-confirm-range")) { slideRelease(e.target); }
  });
});

// ---------------------------------------------------------------------------
// Backup and restore
// ---------------------------------------------------------------------------

function _backupFacts(seed, data) {
  ["name", "created", "database", "files", "size", "source", "by"].forEach(function (key) {
    var dd = document.getElementById(seed + "-" + key);
    if (!dd) { return; }
    var dt = document.getElementById(seed + "-" + key + "-dt");
    dd.textContent = data[key] || "";
    dd.hidden = !data[key];
    if (dt) { dt.hidden = !data[key]; }
  });
}

// Emptied on every open and close: a typed key is for one restore and is never kept.
function _backupKey(seed, needed) {
  var row = document.getElementById(seed + "-keyrow");
  if (!row) { return null; }
  var key = document.getElementById(seed + "-key");
  key.value = "";
  key.disabled = !needed;
  row.hidden = !needed;
  return needed ? key : null;
}

function openBackupDialog(seed, btn) {
  var modal = document.getElementById(seed + "-modal");
  if (!modal) { return; }
  modal.querySelector("#" + seed + "-form").action = btn.dataset.url;
  _backupFacts(seed, btn.dataset);
  resetSlide(seed);
  var key = _backupKey(seed, !!btn.dataset.needsKey);
  var note = document.getElementById(seed + "-note");
  if (note) { note.textContent = ""; }
  var of = document.getElementById(seed + "-of");
  if (of) { of.value = btn.dataset.name || ""; }
  _backupGate(seed, !key);
  modal.style.display = "flex";
  if (key) { key.focus(); }
}

// A dialog asking for a key keeps its action off until the server calls the typed key valid.
function _backupGate(seed, open) {
  ["-arm", "-go"].forEach(function (part) {
    var btn = document.getElementById(seed + part);
    if (btn) { btn.disabled = !open; }
  });
}

// Off again on every keystroke, and an armed slide disarms: the key it was armed with is gone.
document.addEventListener("input", function (e) {
  var row = e.target.closest && e.target.closest(".modal-key");
  if (!row) { return; }
  var seed = row.id.replace(/-keyrow$/, "");
  _backupGate(seed, false);
  resetSlide(seed);
});

document.body.addEventListener("htmx:afterSwap", function (e) {
  var note = e.detail.target;
  if (!note.closest || !note.closest(".modal-key")) { return; }
  _backupGate(note.id.replace(/-note$/, ""), !!note.querySelector(".is-ready"));
});

function closeBackupDialog(seed) {
  var modal = document.getElementById(seed + "-modal");
  if (!modal) { return; }
  modal.style.display = "none";
  resetSlide(seed);
  _backupKey(seed, false);
}

document.addEventListener("click", function (e) {
  if (!e.target.closest) { return; }
  var open = e.target.closest("[data-backup-dialog]");
  if (open) { openBackupDialog(open.dataset.backupDialog, open); }
  var arm = e.target.closest("[data-arm-slide]");
  if (arm) { armSlide(arm.dataset.armSlide); }
});

// The form's one text field: Enter would submit it past the slide, so Enter arms the slide instead.
document.addEventListener("keydown", function (e) {
  var field = e.key === "Enter" && e.target.closest && e.target.closest("[data-enter-arms]");
  if (field) {
    e.preventDefault();
    var arm = document.getElementById(field.dataset.enterArms + "-arm");
    if (arm && !arm.disabled) { armSlide(field.dataset.enterArms); }
  }
});

// The dialog that posted it steps aside for the working one.
document.addEventListener("submit", function (e) {
  var form = e.target;
  var working = form.dataset.working && document.getElementById(form.dataset.working);
  if (!working) { return; }
  var own = form.closest(".modal-overlay");
  if (own) { own.style.display = "none"; }
  working.hidden = false;
});

function workingFor(el) {
  var form = el.closest && el.closest("form[data-working]");
  return form && document.getElementById(form.dataset.working);
}

document.addEventListener("htmx:xhr:progress", function (e) {
  var working = workingFor(e.target);
  var pct = working && working.querySelector("[data-pct]");
  var d = e.detail || {};
  if (!pct || !d.lengthComputable || !d.total) { return; }
  pct.textContent = Math.round((d.loaded / d.total) * 100) + "%";
  pct.hidden = false;
});

// Only on failure: a success answers with a redirect, and the overlay stays up until the next page.
document.addEventListener("htmx:afterRequest", function (e) {
  var working = workingFor(e.target);
  if (working && !e.detail.successful) { working.hidden = true; }
});

// A download leaves the page where it is, so its dialog closes itself. After this event: the form is read once it ends.
document.addEventListener("submit", function (e) {
  var seed = e.target.dataset && e.target.dataset.closes;
  if (seed) { setTimeout(function () { closeBackupDialog(seed); }, 0); }
});

// ---------------------------------------------------------------------------
// Tables
// ---------------------------------------------------------------------------

// The checkbox and ID columns stay put while a table scrolls sideways.
// Measured on every scroll too: a table drawn while hidden has no widths yet.
function lockColumns(box) {
  var row = box.querySelector(".table > thead > tr");
  if (!row) { return; }
  var table = row.closest(".table"), left = 0, lock = [], cell = row.firstElementChild;
  ["sel", "id"].forEach(function (key) {
    if (!cell || !cell.classList.contains("col-" + key)) { return; }
    table.style.setProperty("--lock-" + key, left + "px");
    left += cell.getBoundingClientRect().width;
    lock.push(key);
    cell = cell.nextElementSibling;
  });
  if (lock.length) { table.dataset.lock = lock.join(" "); } else { delete table.dataset.lock; }
  box.classList.toggle("is-locked", lock.length > 0 && box.scrollLeft > 0);
  box.classList.toggle("is-wide", box.scrollWidth - box.clientWidth > 1);

  // The right fade sits only while more columns lie that way; the left one rides on is-locked.
  box.classList.toggle("can-right", box.scrollLeft + box.clientWidth < box.scrollWidth - 1);
}
document.addEventListener("scroll", function (e) {
  if (e.target.classList && e.target.classList.contains("table-scroll")) { lockColumns(e.target); }
}, true);

// A row's URL is its Overview; data-rows-edit (base.html) is the user's Open rows in Edit, where they may edit.
function openRow(url, newTab) {
  var to = document.body.hasAttribute("data-rows-edit") ? url + "edit/" : url;
  if (newTab) { window.open(to, "_blank", "noopener"); } else { window.location = to; }
}

// ---------------------------------------------------------------------------
// Tooltips
// ---------------------------------------------------------------------------

// data-why says why a control is greyed out, shown only while it is; data-tip is a hint, always shown.
// Otherwise a control showing no text gets its name, and so does an icon that says something on its own.
var TIP_TARGETS = "[data-why], [data-tip], a, button, .btn, .icon-btn, .entity-tab, .side-icon, span[role='img'][aria-label]";
var TIP_OFF = ".is-off, [aria-disabled='true'], :disabled";

// A name waits, so moving across a row of icons flashes nothing; a reason or a hint shows at once.
var TIP_DELAY = 1000;
var TIP_FADE = 150;
var tipBox = null, tipOwner = null, tipTimer = 0;

// Rendered text only: a compact toolbar shrinks its labels to font-size 0, the compact sidebar to zero width.
function showsText(el) {
  var walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (var n = walk.nextNode(); n; n = walk.nextNode()) {
    if (!n.nodeValue.trim()) { continue; }
    var p = n.parentElement, s = getComputedStyle(p), r = p.getBoundingClientRect();
    if (parseFloat(s.fontSize) > 0 && s.visibility !== "hidden" && r.width > 0 && r.height > 0) { return true; }
  }
  return false;
}

// [text, explains]: a reason or a hint is drawn apart from a control's plain name.
function tipText(el) {
  if (el.dataset.why && el.matches(TIP_OFF)) { return [el.dataset.why, true]; }
  if (el.dataset.tip) { return [el.dataset.tip, true]; }

  // The auto sidebar opens under the pointer, so its labels are about to show.
  if (el.closest(".sidebar.auto .sidenav") || showsText(el)) { return ["", false]; }
  return [el.getAttribute("aria-label") || el.textContent.replace(/\s+/g, " ").trim(), false];
}

// Kept TIP_EDGE inside the page's own margins, so a tip from a table's last column stays clear of its border.
var TIP_EDGE = 8;

function tipBounds(el) {
  var box = el.closest(".content");
  if (!box) { return { left: TIP_EDGE, right: window.innerWidth - TIP_EDGE }; }
  var r = box.getBoundingClientRect(), s = getComputedStyle(box);
  return { left: Math.max(TIP_EDGE, r.left + parseFloat(s.paddingLeft) + TIP_EDGE),
           right: Math.min(window.innerWidth - TIP_EDGE, r.right - parseFloat(s.paddingRight) - TIP_EDGE) };
}

// Above, or below when there is no room.
function placeTip(el) {
  var r = el.getBoundingClientRect(), t = tipBox.getBoundingClientRect(), gap = 6, b = tipBounds(el);
  var below = r.top - t.height - gap < 4;
  var mid = r.left + r.width / 2;
  tipBox.style.top = (below ? r.bottom + gap : r.top - t.height - gap) + "px";
  tipBox.style.left = Math.max(b.left, Math.min(mid - t.width / 2, b.right - t.width)) + "px";
}

function showTip(el) {
  var got = tipText(el), text = got[0], explains = got[1];
  if (!text) { return; }
  if (!tipBox) {
    tipBox = document.createElement("div");
    tipBox.className = "tip";
    tipBox.setAttribute("role", "tooltip");
    document.body.appendChild(tipBox);
  }
  tipBox.textContent = "";
  tipBox.classList.toggle("is-why", explains);
  var icon = explains && document.getElementById("tip-why-icon");
  if (icon) { tipBox.appendChild(icon.content.cloneNode(true)); }
  tipBox.appendChild(document.createTextNode(text));
  tipBox.hidden = false;
  placeTip(el);

  // In only: hiding is instant.
  tipBox.animate([{ opacity: 0 }, { opacity: 1 }], { duration: TIP_FADE, easing: "ease-out" });
}

function hideTip() {
  clearTimeout(tipTimer);
  tipOwner = null;
  if (tipBox) { tipBox.hidden = true; }
}

document.addEventListener("mouseover", function (e) {
  var el = e.target.closest ? e.target.closest(TIP_TARGETS) : null;
  if (el === tipOwner) { return; }
  hideTip();
  if (!el) { return; }
  tipOwner = el;
  var now = el.dataset.tip || (el.dataset.why && el.matches(TIP_OFF));
  tipTimer = setTimeout(function () { if (tipOwner === el && el.isConnected) { showTip(el); } }, now ? 0 : TIP_DELAY);
});
["mousedown", "scroll", "keydown"].forEach(function (type) { document.addEventListener(type, hideTip, true); });
document.addEventListener("htmx:beforeSwap", hideTip);

// ---------------------------------------------------------------------------
// Page load
// ---------------------------------------------------------------------------

// Drops ?once=1 from the address bar, so F5 does not apply the filter again (views._ONCE).
document.addEventListener("DOMContentLoaded", function () {
  if (new URLSearchParams(window.location.search).get("once") === "1") {
    history.replaceState(history.state, "", window.location.pathname + window.location.hash);
  }
});

// The attribute only, never localStorage: an unsaved preview must not follow the user around the app.
document.addEventListener("DOMContentLoaded", function () {
  var root = document.documentElement;
  var pick = function (name) { return document.querySelector('form[data-guard] [name="' + name + '"]'); };
  var theme = pick("theme"), corners = pick("corners"), different = pick("different_thumbnail_corners"), thumb = pick("thumbnail_corners");
  if (theme) {
    theme.addEventListener("change", function () { root.setAttribute("data-theme", theme.value); });
  }
  if (!corners) { return; }
  var apply = function () {
    root.setAttribute("data-corners", corners.value);
    if (different && thumb) { root.setAttribute("data-thumbnail-corners", different.checked ? thumb.value : corners.value); }
  };
  [corners, different, thumb].forEach(function (el) { if (el) { el.addEventListener("change", apply); } });
});

// ---------------------------------------------------------------------------
// Sidebar
// ---------------------------------------------------------------------------

// Read back by theme.js on the page this opens; a new tab or an in-page link would leave it for a later load.
document.addEventListener("click", function (e) {
  var a = e.target.closest && e.target.closest(".sidebar.auto a[href]");
  if (!a || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) { return; }
  if (a.target || a.getAttribute("href").charAt(0) === "#") { return; }
  try { sessionStorage.setItem("jaitool:side-open", new URL(a.href, location.href).pathname); } catch (err) {}
});

function releaseSidebar() {
  document.documentElement.removeAttribute("data-side-open");
}

// Held open only while the pointer is still on it: off the sidebar or out of the window lets it collapse.
document.addEventListener("mouseover", function (e) {
  if (!(e.target.closest && e.target.closest(".sidebar"))) { releaseSidebar(); }
});
document.addEventListener("mouseout", function (e) {
  if (!e.relatedTarget) { releaseSidebar(); }
});

// ---------------------------------------------------------------------------
// Dirty guard
// ---------------------------------------------------------------------------

var _dirtyGuard = { form: null, snapshot: null, target: "", discard: null, forced: false };

function _guardSnapshot(form) {
  var parts = [];
  new FormData(form).forEach(function (value, key) {
    if (key === "csrfmiddlewaretoken" || key === "next") { return; }

    // Reduced to name:size, or an unpicked file's identity alone would mark every form dirty.
    if (value instanceof File) { parts.push(key + "=file:" + value.name + ":" + value.size); return; }
    parts.push(key + "=" + value);
  });
  return parts.sort().join("&");
}

function _guardIsDirty() {
  var g = _dirtyGuard;
  if (g.forced) { return true; }
  return !!(g.form && g.snapshot !== null && _guardSnapshot(g.form) !== g.snapshot);
}

// On the way out by the page's own choice, so neither the dialog nor the browser's prompt fires.
function _guardOff() {
  _dirtyGuard.snapshot = null;
  _dirtyGuard.forced = false;
}

function openUnsaved(href) {
  _dirtyGuard.target = href;
  var modal = document.getElementById("unsaved-modal");
  if (modal) { modal.style.display = "flex"; }
}

function closeUnsavedModal() {
  var modal = document.getElementById("unsaved-modal");
  if (modal) { modal.style.display = "none"; }
  _dirtyGuard.target = "";
}

function unsavedDiscard() {
  var to = _dirtyGuard.target;
  closeUnsavedModal();
  _guardOff();
  if (to) { window.location.assign(to); }
}

function unsavedSave() {
  var g = _dirtyGuard;
  if (!g.form) { return; }
  var nxt = g.form.querySelector('input[name="next"]');
  if (!nxt) {
    nxt = document.createElement("input");
    nxt.type = "hidden";
    nxt.name = "next";
    g.form.appendChild(nxt);
  }
  nxt.value = g.target;

  // Another tab of this page: the form posts to the address, and the view returns to the tab it names.
  if (g.target.charAt(0) === "?") { history.replaceState(null, "", g.target); }
  _guardOff();
  closeUnsavedModal();

  // requestSubmit, not submit(): it runs the form's own handlers and respects novalidate.
  if (g.form.requestSubmit) { g.form.requestSubmit(); } else { g.form.submit(); }
}

document.addEventListener("click", function (e) {
  var btn = e.target.closest && e.target.closest("[data-unsaved]");
  if (!btn) { return; }
  if (btn.dataset.unsaved === "save") { unsavedSave(); } else { unsavedDiscard(); }
});

// A fresh GET, not location.reload(): after a failed save this page IS a POST response.
function discardChanges() {
  if (!_dirtyGuard.form || !_guardIsDirty()) { return; }
  _guardOff();
  var query = new URLSearchParams(window.location.search);

  // Without copy, so Clear form on a duplicate empties it instead of copying the source again.
  query.delete("copy");
  var rest = query.toString();
  window.location.assign(window.location.pathname + (rest ? "?" + rest : ""));
}

function _syncDiscard() {
  var btn = _dirtyGuard.discard;
  if (!btn) { return; }
  var dirty = _guardIsDirty();
  btn.classList.toggle("is-off", !dirty);
  if (dirty) { btn.removeAttribute("aria-disabled"); } else { btn.setAttribute("aria-disabled", "true"); }
}

document.addEventListener("DOMContentLoaded", function () {
  // The form IS .edit-main, so an ".edit-main form" selector matches nothing.
  var form = document.querySelector("form[data-guard]") || document.querySelector("form.edit-main");
  if (!form) { return; }
  _dirtyGuard.form = form;
  _dirtyGuard.discard = form.querySelector("[data-discard]");

  // After a failed save it shows the typed values: dirty, though the snapshot is taken from them.
  _dirtyGuard.forced = !!(_dirtyGuard.discard && !_dirtyGuard.discard.classList.contains("is-off"));

  // A tick later: the item and assembly forms build their fields in Alpine, so a snapshot now is empty.
  setTimeout(function () { _dirtyGuard.snapshot = _guardSnapshot(form); _syncDiscard(); }, 0);

  if (_dirtyGuard.discard) {
    _dirtyGuard.discard.addEventListener("click", discardChanges);
    var sync = function () { setTimeout(_syncDiscard, 0); };
    document.addEventListener("input", sync, true);
    document.addEventListener("change", sync, true);

    // And click: the picker's Save/Remove and Alpine's custom-field buttons move no form control.
    document.addEventListener("click", sync, true);
  }

  // Saving leaves the page too, and must not be asked about.
  form.addEventListener("submit", _guardOff);
});

// A plain link away from the page: a tab, the sidebar. Not a new tab, a download or an htmx swap.
function _leavingHref(e) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) { return ""; }
  var link = e.target.closest && e.target.closest("a[href]");
  if (!link || link.target === "_blank" || link.hasAttribute("download") || link.hasAttribute("hx-get")) {
    return "";
  }
  var href = link.getAttribute("href");
  return href && href.charAt(0) !== "#" ? href : "";
}

document.addEventListener("click", function (e) {
  if (!_guardIsDirty()) { return; }
  var href = _leavingHref(e);
  if (!href) { return; }
  e.preventDefault();
  openUnsaved(href);
});

// Closing the tab, reloading and the browser's Back get the browser's own prompt: no page may word it.
window.addEventListener("beforeunload", function (e) {
  if (!_guardIsDirty()) { return; }
  e.preventDefault();
  e.returnValue = "";
});

// ---------------------------------------------------------------------------
// Layout fit
// ---------------------------------------------------------------------------

// The floor: below it the page scrolls instead, or the box would shrink to a sliver.
var FIT_MIN = 320;

function pageScroller() {
  var boxes = [].filter.call(document.querySelectorAll(".content .card-scroll, .content .table-scroll"),
    function (el) { return el.getClientRects().length && !el.closest(".modal-overlay"); });
  return boxes.length === 1 ? boxes[0] : null;
}

function toolsWrap(tools) {
  var top = null, wrapped = false;
  tools.querySelectorAll(".table-controls > *, .toolbar-actions > *, .tool-group > *, .contents > .btn").forEach(function (el) {
    var r = el.getBoundingClientRect();
    if (!r.width && !r.height) { return; }
    if (top === null) { top = r.top; } else if (Math.abs(r.top - top) > 8) { wrapped = true; }
  });
  return wrapped;
}

// Measured with the labels back on, or a wider window could never bring them back.
function fitTools() {
  document.querySelectorAll(".table-tools").forEach(function (tools) {
    tools.classList.remove("is-compact", "is-stacked");
    if (toolsWrap(tools)) {
      tools.classList.add("is-compact");
      tools.classList.toggle("is-stacked", toolsWrap(tools));
    }
  });
  document.querySelectorAll(".info-bar").forEach(function (bar) {
    var filters = bar.querySelector(".bar-filters"), first = bar.querySelector(".bar-filter");
    bar.classList.remove("is-packed");
    bar.classList.toggle("is-crowded", !!first && filters.scrollWidth - filters.clientWidth > 1);

    // The whole bar scrolls once the facts would cover even the first filter.
    bar.classList.toggle("is-packed", first
      ? filters.getBoundingClientRect().width + 0.5 < first.getBoundingClientRect().width
      : bar.scrollWidth - bar.clientWidth > 1);
  });
}

function fitToWindow() {
  fitTools();
  document.querySelectorAll(".edit-main.card").forEach(function (card) {
    if (!card.querySelector(":scope > .card-scroll")) { return; }
    var content = card.closest(".content");
    var below = content ? parseFloat(getComputedStyle(content).paddingBottom) : 0;
    var top = card.getBoundingClientRect().top + window.scrollY;
    card.style.maxHeight = Math.max(FIT_MIN, window.innerHeight - top - below) + "px";
  });
  var lone = pageScroller();
  document.querySelectorAll(".table-scroll").forEach(function (box) {
    if (box !== lone) {
      box.style.maxHeight = "";
    } else {
      var r = box.getBoundingClientRect();
      var content = box.closest(".content");
      var below = content ? content.getBoundingClientRect().bottom - r.bottom : 0;
      box.style.maxHeight = Math.max(FIT_MIN, window.innerHeight - r.top - window.scrollY - below) + "px";
    }
    padForBars(box);
    lockColumns(box);
  });
}

// Overlay scrollbars (Firefox on Windows 11) take no room, so a box that scrolls gives them strips of their own.
var _overlayBars = null;

function padForBars(box) {
  if (_overlayBars === null) {
    var probe = document.createElement("div");
    probe.style.cssText = "position: absolute; width: 50px; height: 50px; overflow: scroll; visibility: hidden";
    document.body.appendChild(probe);
    _overlayBars = probe.offsetWidth === probe.clientWidth;
    probe.remove();
  }
  if (!_overlayBars) { return; }

  // Twice: the room made for one bar can make the box overflow on the other axis. Over 1px: rounding.
  for (var i = 0; i < 2; i++) {
    box.classList.toggle("bar-x", box.scrollWidth - box.clientWidth > 1);
    box.classList.toggle("bar-y", box.scrollHeight - box.clientHeight > 1);
  }

  // The bottom strip is pinned to the box, not the wider table, so its line can stop at the side strip.
  box.style.setProperty("--box-w", box.clientWidth + "px");
}
document.body.addEventListener("htmx:afterSettle", fitToWindow);
document.addEventListener("DOMContentLoaded", function () {
  var content = document.querySelector(".content");

  // A frame later: resizing what is observed inside its own callback trips the browser's loop guard.
  if (content) { new ResizeObserver(function () { requestAnimationFrame(fitToWindow); }).observe(content); }

  // Shown only once finished, after the deferred passes Alpine and the search selects queued before this timer; else app.css shows it at 2 s.
  setTimeout(function () {
    fitToWindow();
    document.documentElement.setAttribute("data-ready", "");
  }, 0);
});
window.addEventListener("resize", fitToWindow);

// ---------------------------------------------------------------------------
// Wheel scroll
// ---------------------------------------------------------------------------

// The page scrolls though its computed overflow says visible, hence the scrollingElement case.
function canScroll(el, dx, dy) {
  var room = dy ? el.scrollHeight - el.clientHeight : el.scrollWidth - el.clientWidth;
  if (room <= 0) { return false; }
  if (el !== document.scrollingElement
      && !/auto|scroll/.test(getComputedStyle(el)[dy ? "overflowY" : "overflowX"])) { return false; }
  var at = dy ? el.scrollTop : el.scrollLeft;
  return (dy || dx) > 0 ? at < room - 1 : at > 0;
}

function popupScroller(overlay) {
  var boxes = [].filter.call(overlay.querySelectorAll("*"), function (el) {
    return el.scrollHeight > el.clientHeight && /auto|scroll/.test(getComputedStyle(el).overflowY);
  });
  return boxes.length === 1 ? boxes[0] : null;
}

// A notch within this many ms aims from the last one's target, or notches mid-flight lose distance.
var WHEEL_CHAIN = 400;
var _wheelAim = null;

document.addEventListener("wheel", function (e) {
  var t = e.target;
  if (e.ctrlKey || e.defaultPrevented || !t.closest || t.closest(".sidebar")) { return; }
  var dx = e.deltaX, dy = e.deltaY;
  if (e.shiftKey && !dx) { dx = dy; dy = 0; }
  if (Math.abs(dx) > Math.abs(dy)) { dy = 0; } else { dx = 0; }
  if (!dx && !dy) { return; }
  var overlay = t.closest(".modal-overlay");
  for (var el = t; el && el !== overlay; el = el.parentElement) {
    if (canScroll(el, dx, dy)) { return; }
  }
  var box = overlay ? popupScroller(overlay) : pageScroller();
  if (!overlay && !box) { return; }
  e.preventDefault();
  if (!box) { return; }
  var unit = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? box.clientHeight : 1;

  // A mouse notch animates like a native one; a trackpad's small steps must not, or the box trails.
  var notch = e.deltaMode !== 0 || Math.abs(dx || dy) >= 50;
  var now = Date.now();
  var from = notch && _wheelAim && _wheelAim.box === box && now - _wheelAim.at < WHEEL_CHAIN
    ? _wheelAim : { top: box.scrollTop, left: box.scrollLeft };
  var aim = {
    box: box, at: now,
    top: Math.max(0, Math.min(box.scrollHeight - box.clientHeight, from.top + dy * unit)),
    left: Math.max(0, Math.min(box.scrollWidth - box.clientWidth, from.left + dx * unit)),
  };
  box.scrollTo({ top: aim.top, left: aim.left, behavior: notch ? "smooth" : "auto" });
  _wheelAim = notch ? aim : null;
}, { passive: false });

// ---------------------------------------------------------------------------
// Map
// ---------------------------------------------------------------------------

// The pin's size lives here only: .map-pin is sized from iconSize, and the anchor derives from it.
var PIN = 48;
var MAP_ZOOM = 16;

// No teardown: if the map ever lands in something swapped, call remove(), or Leaflet's listeners leak.
function locationMap() {
  return {
    map: null,
    home: null,
    tileError: false,
    start() {
      var cfg = JSON.parse(document.getElementById("map-config").textContent);
      var canvas = this.$refs.canvas;
      if (!window.L || !canvas) { return; }
      this.home = [cfg.latitude, cfg.longitude];
      var map = L.map(canvas, {
        center: this.home,
        zoom: MAP_ZOOM,
        scrollWheelZoom: true,
        zoomControl: false,
      });
      var zoom = L.control.zoom({
        zoomInText: this.$refs.zoomIn.innerHTML, zoomOutText: this.$refs.zoomOut.innerHTML,
        zoomInTitle: this.$refs.zoomIn.dataset.label, zoomOutTitle: this.$refs.zoomOut.dataset.label,
      });
      zoom.addTo(map);

      // Leaflet also sets title, whose browser tooltip would show beside the app's.
      zoom.getContainer().querySelectorAll("[title]").forEach(function (a) { a.removeAttribute("title"); });
      zoom.getContainer().appendChild(this.$refs.center);
      if (cfg.tiles) {
        var self = this;
        var tiles = L.tileLayer(cfg.tileUrl, {
          attribution: cfg.attribution,
          maxZoom: 19,

          // Or OSM answers 403: Django's same-origin policy sends third parties no Referer.
          referrerPolicy: cfg.referrerPolicy || undefined,
        });
        tiles.on("tileerror", function () { self.tileError = true; });
        tiles.addTo(map);
      }
      var art = this.$refs.pin ? this.$refs.pin.innerHTML : "";
      L.marker([cfg.latitude, cfg.longitude], {
        title: cfg.title,

        // A divIcon: only L.Icon.Default would request images/marker-icon.png, which is not vendored.
        icon: L.divIcon({
          html: art,
          className: "map-pin-wrap",
          iconSize: [PIN, PIN],
          iconAnchor: [PIN / 2, PIN],
        }),
      }).addTo(map);
      this.map = map;

      // Leaflet measures at creation, and x-init can run before the page is laid out.
      requestAnimationFrame(function () { map.invalidateSize(); });
    },

    // Raw: Leaflet misbehaves when its map is called through Alpine's reactive proxy.
    recenter() {
      if (this.map) { window.Alpine.raw(this.map).setView(window.Alpine.raw(this.home), MAP_ZOOM); }
    },
  };
}

// ---------------------------------------------------------------------------
// Swaps
// ---------------------------------------------------------------------------

// Cloudflare's verification shows only as a full page: a background request that gets it just fails.
function reloadIfChallenged(mitigated) {
  if (mitigated !== "challenge") { return; }

  // Not on a page this fresh: one that fetches a region on load would reload forever.
  if (performance.now() < 10000) { return; }

  // A fresh GET, not location.reload(): after a failed save this page IS a POST response.
  window.location.assign(window.location.pathname + window.location.search);
}

document.addEventListener("htmx:responseError", function (e) {
  reloadIfChallenged(e.detail.xhr.getResponseHeader("cf-mitigated"));
});

// The reload URL must carry no size param: it comes off pre-swap markup and would be saved back.
function reloadTableRegion(controls) {
  var values = {};
  var keep = controls.dataset.keep ? document.querySelectorAll(controls.dataset.keep) : [];
  for (var i = 0; i < keep.length; i++) {
    if (keep[i].name) { values[keep[i].name] = keep[i].value; }
  }
  window.htmx.ajax("GET", controls.dataset.reload,
                   { target: controls.dataset.region, swap: "innerHTML", values: values });
}

function reloadSiblingRegions(own) {
  var all = document.querySelectorAll(".table-controls[data-reload][data-region]");
  for (var i = 0; i < all.length; i++) {
    if (all[i].dataset.region !== own.dataset.region) { reloadTableRegion(all[i]); }
  }
}

// After the swap, not on change: a sibling fetched before the size is stored reads the old one.
document.body.addEventListener("htmx:afterSwap", function (e) {
  var src = e.detail && e.detail.requestConfig && e.detail.requestConfig.elt;
  if (!src || !src.classList || !src.classList.contains("pager-size")) { return; }
  var own = src.closest ? src.closest(".pager") : null;
  if (!own || !own.dataset.sync) { return; }
  reloadSiblingRegions(own);
});

document.body.addEventListener("htmx:afterSwap", function (e) {
  if (window.Alpine) { window.Alpine.initTree(e.target); }
});

// open is read before the swap: it is gone once Alpine's flush has run, and it rides on the element.
document.body.addEventListener("htmx:beforeSwap", function () {
  if (!window.Alpine) { return; }
  document.querySelectorAll("[hx-preserve][x-data]").forEach(function (el) {
    var data = window.Alpine.$data(el);
    var mine = !!(data && data.$el === el);
    el._pd_reopen = mine && !!data.open;
    el._pd_cfopen = mine && data.cfOpen ? Object.assign({}, data.cfOpen) : null;
    el._pd_dateon = mine ? data.dateOn : null;
  });
});

// A preserved component keeps the ticks it was built with, so it is rebuilt from the swapped payload.
document.body.addEventListener("htmx:afterSwap", function (e) {
  if (!window.Alpine || !e.target || !e.target.querySelectorAll) { return; }

  // The swapped region only: Show columns swaps just .table-scroll, so the page holds a stale payload.
  var nodes = e.target.querySelectorAll("[hx-preserve][x-data]");
  if (!nodes.length) { return; }

  // After Alpine's own observer, which would otherwise tear down what was just built.
  setTimeout(function () {
    nodes.forEach(function (el) {
      if (!document.contains(el)) { return; }
      window.Alpine.destroyTree(el);

      // Alpine skips a node still carrying _x_marker, which leaves a rebuild half done.
      delete el._x_marker;
      window.Alpine.initTree(el);
      var data = window.Alpine.$data(el);
      if (el._pd_dateon) { data.dateOn = el._pd_dateon; }
      if (el._pd_reopen) {
        data.open = true;
        if (el._pd_cfopen) { data.cfOpen = el._pd_cfopen; }
      }
    });
  }, 0);
});

// ---------------------------------------------------------------------------
// Setup and accounts
// ---------------------------------------------------------------------------

function setupBusy(form) {
  var actions = form && form.querySelector(".setup-actions");
  if (!actions) { return; }
  var go = actions.querySelector("button[type=submit]");

  // Safe to disable: Finish carries no name, so it was never part of the form data.
  if (go) { go.disabled = true; }
  var back = actions.querySelector("a.btn");

  // Removed, not hidden: .btn's display beats the browser's [hidden] rule.
  if (back) { back.remove(); }
}

// A disabled level is not posted, so the server keeps it; data-own is what turning Admin off restores.
function userAccess() {
  return {
    onAdmin(on) {
      this.$root.querySelectorAll("select[data-own]").forEach(function (sel) {
        if (on) {
          sel.dataset.own = sel.value;

          // The last option is the top rung, the one every admin holds.
          sel.value = sel.options[sel.options.length - 1].value;
        } else {
          sel.value = sel.dataset.own;
        }

        // The disabled attribute is what searchSelect observes, so this also redraws its trigger.
        sel.disabled = on;
      });
    },
  };
}

// navigator.clipboard exists only on https and localhost; without it the link shows in a box instead.
function copyLink() {
  return {
    canCopy: !!(window.isSecureContext && navigator.clipboard),
    copied: false,
    copy() {
      var self = this;
      navigator.clipboard.writeText(this.$el.closest("[data-url]").dataset.url).then(function () {
        self.copied = true;
        setTimeout(function () { self.copied = false; }, 2000);
      }, function () { self.canCopy = false; });
    },
  };
}

// ---------------------------------------------------------------------------
// Table tools
// ---------------------------------------------------------------------------

// The sentences are translated, so they ride in on the JSON block in _table_tools.html.
function ttMsg(key) {
  var el = document.getElementById("tt-msg");
  return (el ? JSON.parse(el.textContent) : {})[key];
}

function refusalMsg(boxes, attr) {
  var reasons = {};
  boxes.forEach(function (cb) { if (cb.dataset[attr]) { reasons[cb.dataset[attr]] = 1; } });
  var keys = Object.keys(reasons);
  return (keys.length === 1 && ttMsg(attr + "_" + keys[0])) || ttMsg(attr);
}

function flashToast(text) {
  var box = document.querySelector(".toast-container");
  if (!box) {
    box = document.createElement("div");
    box.className = "toast-container";
    document.body.appendChild(box);
  }
  var t = document.createElement("div");
  t.className = "toast error toast-auto toast-hidden";
  var head = document.createElement("span");
  head.className = "toast-heading";
  head.textContent = text;
  t.appendChild(head);
  box.appendChild(t);
  armToasts();
}

// One toast per reason: every file past the limit shares the same one.
function flashRejects(rejects) {
  rejects.filter(function (r, i) { return rejects.indexOf(r) === i; }).forEach(flashToast);
}

function addHidden(form, name, value) {
  var i = document.createElement("input");
  i.type = "hidden"; i.name = name; i.value = value;
  form.appendChild(i);
}

function tableTools(labelUrl, csrf, moveUrl, defaultLocationId, deleteUrl) {
  return {
    moveOpen: false,
    deleteOpen: false,
    deleteNames: [],
    deleteMode: "bulk",
    deleteToken: "",
    moveMode: "bulk",
    moveToken: "",
    moveNames: [],
    moveSkipped: 0,
    moveTargetType: "location",
    moveTargetId: "",
    defaultLocationId: defaultLocationId || "",
    boxes() { return Array.from(this.$root.querySelectorAll(".sel-box")); },
    head() { return this.$root.querySelector(".sel-all"); },
    visibleBoxes() { return this.boxes(); },
    checkedBoxes() {
      return this.boxes().filter(function (cb) { return cb.checked; });
    },
    toggleAll(on) {
      this.visibleBoxes().forEach(function (cb) { cb.checked = on; });
    },
    syncHead() {
      var v = this.visibleBoxes();
      var h = this.head();
      if (h) { h.checked = v.length > 0 && v.every(function (cb) { return cb.checked; }); }
    },
    generateLabels() {
      var vals = this.checkedBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { flashToast(ttMsg("none")); return; }
      var qs = vals.map(function (v) { return "sel=" + encodeURIComponent(v); }).join("&");
      window.htmx.ajax("GET", labelUrl + "?" + qs, { target: "#tree-modal", swap: "innerHTML" });
    },
    deletableBoxes() {
      return this.checkedBoxes().filter(function (cb) { return !cb.dataset.nodelete; });
    },
    openBulkDelete() {
      var checked = this.checkedBoxes();
      if (!checked.length) { flashToast(ttMsg("none")); return; }
      this.deleteMode = "bulk"; this.deleteToken = "";
      this.deleteNames = this.deletableBoxes().map(function (cb) { return cb.dataset.name || ""; });
      if (!this.deleteNames.length) { flashToast(refusalMsg(checked, "nodelete")); return; }
      this.deleteOpen = true;
    },
    openBulkTreeDelete(url) {
      var checked = this.checkedBoxes();
      if (!checked.length) { flashToast(ttMsg("none")); return; }
      var vals = this.deletableBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { flashToast(refusalMsg(checked, "nodelete")); return; }
      var qs = vals.map(function (v) { return "sel=" + encodeURIComponent(v); }).join("&");
      window.htmx.ajax("GET", url + "?" + qs, { target: "#tree-modal", swap: "innerHTML" });
    },
    openBulkEdit(url) {
      var vals = this.checkedBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { flashToast(ttMsg("none")); return; }
      var qs = vals.map(function (v) { return "sel=" + encodeURIComponent(v); }).join("&");
      window.htmx.ajax("GET", url + "?" + qs, { target: "#tree-modal", swap: "innerHTML" });
    },
    openBulkRestore(url) {
      var vals = this.checkedBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { flashToast(ttMsg("none")); return; }

      // how=bulk titles the dialog Restore multiple, as the button that opened it.
      var qs = vals.map(function (v) { return "sel=" + encodeURIComponent(v); }).join("&") + "&how=bulk";
      window.htmx.ajax("GET", url + "?" + qs, { target: "#tree-modal", swap: "innerHTML" });
    },
    openBulkDownload(url) {
      var vals = this.checkedBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { flashToast(ttMsg("none")); return; }
      window.location = url + "?" + vals.map(function (v) {
        return "sel=" + encodeURIComponent(v);
      }).join("&");
    },
    shownNames(names) { return popupNames(names); },
    countText(json, n) { return countSentence(json, n); },
    openRowDelete(token, name) {
      this.deleteMode = "row"; this.deleteToken = token;
      this.deleteNames = [name || ""];
      this.deleteOpen = true;
    },
    submitDelete() {
      var vals = this.deleteMode === "row"
        ? [this.deleteToken]
        : this.deletableBoxes().map(function (cb) { return cb.value; });
      if (!vals.length) { this.deleteOpen = false; return; }
      var form = document.createElement("form");
      form.method = "post";
      form.action = deleteUrl;
      addHidden(form, "csrfmiddlewaretoken", csrf);
      vals.forEach(function (v) { addHidden(form, "sel", v); });
      addHidden(form, "how", this.deleteMode);
      document.body.appendChild(form);
      form.submit();
    },
    firstOptionValue(sel) {
      var el = this.$root.querySelector(sel);
      var opt = el ? el.querySelector("option") : null;
      return opt ? opt.value : "";
    },
    locationDefault() {
      return this.defaultLocationId || this.firstOptionValue(".assign-loc-select");
    },
    targetDefault() {
      return this.moveTargetType === "location"
        ? this.locationDefault()
        : this.firstOptionValue(".assign-user-select");
    },
    // One row starts from its own due date, so changing only the holder keeps it; several start empty.
    resetTarget(current) {
      this.moveTargetType = "location";
      this.moveTargetId = this.locationDefault();
      var due = this.$refs.moveDue;
      if (due) {
        due.value = current || "";
        if (due._dpRender) { due._dpRender(); }
      }
    },
    get moveDueShown() {
      if (this.moveTargetType === "user") { return true; }
      var opt = this.$root.querySelector('.assign-loc-select option[value="' + this.moveTargetId + '"]');
      return this.moveTargetType === "location" && !!(opt && opt.dataset.site);
    },
    setTargetType(type) {
      if (type === this.moveTargetType) { return; }
      this.moveTargetType = type;
      this.moveTargetId = this.targetDefault();
    },
    assignableBoxes() {
      return this.checkedBoxes().filter(function (cb) { return !cb.dataset.noassign; });
    },
    openBulkMove() {
      var checked = this.checkedBoxes();
      if (!checked.length) { flashToast(ttMsg("none")); return; }
      var ok = this.assignableBoxes();
      if (!ok.length) { flashToast(refusalMsg(checked, "noassign")); return; }
      this.moveMode = "bulk"; this.moveToken = "";
      this.moveNames = ok.map(function (cb) { return cb.dataset.name || ""; });
      this.moveSkipped = checked.filter(function (cb) { return cb.dataset.noassign === "member"; }).length;
      this.resetTarget(ok.length === 1 ? ok[0].dataset.due : "");
      this.moveOpen = true;
    },
    openRowMove(token, due, name) {
      this.moveMode = "row"; this.moveToken = token;
      this.moveNames = [name || ""];
      this.moveSkipped = 0;
      this.resetTarget(due);
      this.moveOpen = true;
    },

    // One row is named, more are counted; ticked rows held in an assembly are counted first.
    moveSub(one, ask, skip) {
      var n = this.moveNames.length;
      var question = n === 1 ? one.split("{name}").join(this.moveNames[0]) : countSentence(ask, n);
      return this.moveSkipped ? countSentence(skip, this.moveSkipped) + " " + question : question;
    },
    submitMove() {
      var tokens = this.moveMode === "row"
        ? [this.moveToken]
        : this.assignableBoxes().map(function (cb) { return cb.value; });
      if (!tokens.length) { this.moveOpen = false; return; }
      var form = document.createElement("form");
      form.method = "post";
      form.action = moveUrl;
      addHidden(form, "csrfmiddlewaretoken", csrf);
      tokens.forEach(function (t) { addHidden(form, "sel", t); });
      addHidden(form, "target_type", this.moveTargetType);
      addHidden(form, "target_id", this.moveTargetType === "unassigned" ? "" : this.moveTargetId);
      if (this.moveDueShown && this.$refs.moveDue) {
        addHidden(form, "due_date", this.$refs.moveDue.value);
      }
      document.body.appendChild(form);
      form.submit();
    },
  };
}

// ---------------------------------------------------------------------------
// Wiring
// ---------------------------------------------------------------------------

// Every name an x-data calls: the CSP build finds a factory only here, never on window.
var FACTORIES = [
  assemblyForm, assemblyItems, bulkEdit, cfFields, checklistBuilder, columnPicker, copyLink, csvDrop,
  defaultThumbnail, emailSend, fileDrop, formPopup, galleryPage, imageField, invoiceAdd, invoiceForm, itemForm,
  locationMap, maintenanceBulkEdit, maintenanceForm, phoneQr, pickAll, qrScan, scheduleField,
  schemaForm, specForm, statusFilter, supplierBuilder, tabbed, tableTools, userAccess,
];

document.addEventListener("alpine:init", function () {
  FACTORIES.forEach(function (f) { window.Alpine.data(f.name, f); });
});

// A row opens on a click anywhere in it but a data-no-row cell or control.
document.addEventListener("click", function (e) {
  if (!e.target.closest || e.target.closest("[data-no-row]")) { return; }
  var tr = e.target.closest("tr[data-href], tr[data-pick-row]");
  if (!tr) { return; }
  if (tr.hasAttribute("data-pick-row")) { pickRow(tr); } else { openRow(tr.dataset.href, e.ctrlKey || e.metaKey); }
});

function linkRow(e) {
  if (e.button !== 1 || !e.target.closest || e.target.closest("[data-no-row]")) { return null; }
  return e.target.closest("tr[data-href]");
}

// A middle press on a row would start the browser's autoscroll instead of opening it.
document.addEventListener("mousedown", function (e) {
  if (linkRow(e)) { e.preventDefault(); }
});

// A middle click never fires click, so a row opens in a new tab from here, as a link would.
document.addEventListener("auxclick", function (e) {
  var tr = linkRow(e);
  if (tr) { e.preventDefault(); openRow(tr.dataset.href, true); }
});

// A dialog in the page is hidden and reset; one htmx loaded is removed.
var MODAL_CLOSE = {
  "backup-delete-modal": function () { closeBackupDialog("backup-delete"); },
  "backup-download-modal": function () { closeBackupDialog("backup-download"); },

  // Not while it runs: each step posts the key again, and closing empties it.
  "backup-reencrypt-modal": function () {
    if (!document.querySelector("#backup-reencrypt-body .progress-bar")) { closeBackupDialog("backup-reencrypt"); }
  },
  "backup-restore-modal": function () { closeBackupDialog("backup-restore"); },
  "row-delete-modal": closeRowDeleteModal,
  "unsaved-modal": closeUnsavedModal,
};

// On the overlay itself only a click on the backdrop counts, never one inside its card.
document.addEventListener("click", function (e) {
  var d = e.target.closest && e.target.closest("[data-dismiss]");
  if (!d || (d.classList.contains("modal-overlay") && e.target !== d)) { return; }
  var overlay = d.closest(".modal-overlay");
  if (!overlay) { return; }
  if (MODAL_CLOSE[overlay.id]) { MODAL_CLOSE[overlay.id](); } else { overlay.remove(); }
});

// A radio group is one stop, on its checked radio, or the first when none is.
function tabStops(root) {
  return [].filter.call(root.querySelectorAll("a[href], button, input, select, textarea, [tabindex]"), function (el) {
    if (el.disabled || el.tabIndex < 0 || el.type === "hidden" || !el.getClientRects().length) { return false; }
    if (el.type !== "radio" || el.checked || !el.name) { return true; }
    var group = root.querySelectorAll('input[type="radio"][name="' + CSS.escape(el.name) + '"]');
    return group[0] === el && ![].some.call(group, function (r) { return r.checked; });
  });
}

// Tab stays inside the popup on top: past its last control it comes round to the first.
document.addEventListener("keydown", function (e) {
  if (e.key !== "Tab") { return; }
  var shown = [].filter.call(document.querySelectorAll(".modal-overlay"), function (el) {
    return el.getClientRects().length;
  });
  var overlay = shown[shown.length - 1];
  if (!overlay) { return; }
  var stops = tabStops(overlay), at = document.activeElement;
  var edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
  if (stops.length && overlay.contains(at) && at !== edge) { return; }
  e.preventDefault();
  if (stops.length) { (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus(); }
});

document.addEventListener("click", function (e) {
  if (!e.target.closest) { return; }
  var csv = e.target.closest("[data-export-csv]");
  if (csv) { exportCsv(csv); }
  var pick = e.target.closest("[data-pick-file]");
  if (pick) { document.getElementById(pick.dataset.pickFile).click(); }
});

// A file box emptied by a cancelled picker posts nothing.
document.addEventListener("change", function (e) {
  var el = e.target;
  if (!el.matches || !el.matches("[data-autosubmit]")) { return; }
  if (el.type === "file" && !el.files.length) { return; }
  el.form.requestSubmit();
});

document.addEventListener("submit", function (e) {
  var form = e.target;
  if (form.hasAttribute("data-close-soon")) { closeModalSoon(form); }
  if (form.hasAttribute("data-setup-busy")) { setupBusy(form); }
});
