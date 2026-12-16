(function () {
  var cfg = window.PORTLINE_CONFIG || {};
  var API_URL = (cfg.API_URL || "").replace(/\/$/, "");

  function showError(msg) {
    if (window.PLToast) {
      window.PLToast(msg);
    }
  }

  function createLocalAdapter() {
    return {
      isDemo: function () { return true; },
      token: function () { return null; },
      apiBase: function () { return ""; },
      needsAuth: function () { return false; },
      canWrite: function () { return true; },
      user: function () { return { email: "demo@portline.local", role: "admin" }; },
      init: async function () { return { ok: true }; },
      login: async function () { return { ok: true }; },
      logout: function () {},
      getShipments: function () { return null; },
      getTrucks: function () { return null; },
      getDocsIndex: function () { return null; },
      listJobs: async function () {
        var s = (window.PLs && PLs.rows && PLs.rows()) || [];
        return s.map(function (x) {
          return {
            ref: x.ref,
            job_ref: x.job_ref || x.ref,
            customer_name: x.cust,
            status: x.status,
            origin: x.origin,
            destination: x.dest,
            port: x.port,
            cargo_description: x.cargo,
            weight_kg: x.weight || 0,
            truck_id: x.truckId,
            truck_name: x.truckName,
            updated_at: new Date().toISOString()
          };
        });
      },
      getJob: async function (jobRef) {
        var jobs = await this.listJobs();
        return jobs.find(function (j) { return j.job_ref === jobRef || j.ref === jobRef; }) || null;
      },
      getJobEvents: async function () { return []; },
      recordJobEvent: async function (jobRef, ev) {
        if (window.PLs && PLs.log) {
          PLs.log(jobRef, "Driver event: " + (ev.event_type || "milestone"));
        }
        return { ok: true };
      },
      listAvailableTrucks: async function () {
        var t = (window.PL && PL.trucks && PL.trucks()) || [];
        return t.filter(function (x) { return x.status === "Available" && !x.assign; });
      },
      assignTruckToJob: async function (jobRef, truckId, force) {
        if (window.PL && PL.assign) {
          return PL.assign(jobRef, truckId, force);
        }
        return { ok: true };
      },
      createPickupRequest: async function () { return { ok: true }; }
    };
  }

  function createApiAdapter(baseUrl) {
    var accessToken = null;
    var currentUser = null;
    var cache = { shipments: [], trucks: [], docs: {} };
    var ready = false;

    function getRefresh() {
      try { return sessionStorage.getItem("pl_refresh_token"); } catch (e) { return null; }
    }
    function setRefresh(tok) {
      try {
        if (tok) sessionStorage.setItem("pl_refresh_token", tok);
        else sessionStorage.removeItem("pl_refresh_token");
      } catch (e) {}
    }

    async function rawFetch(path, opts, retry) {
      opts = opts || {};
      var headers = Object.assign({}, opts.headers || {});
      if (accessToken) headers["Authorization"] = "Bearer " + accessToken;
      var res = await fetch(baseUrl + path, Object.assign({}, opts, { headers: headers }));
      if (res.status === 401 && !retry && getRefresh()) {
        var ok = await tryRefresh();
        if (ok) return rawFetch(path, opts, true);
      }
      if (!res.ok) {
        var errMsg = "Request failed (" + res.status + ")";
        try {
          var data = await res.json();
          if (data && data.message) errMsg = data.message;
        } catch (e) {}
        throw new Error(errMsg);
      }
      if (res.status === 204) return null;
      return res;
    }

    async function jsonFetch(path, opts) {
      var res = await rawFetch(path, opts, false);
      return res ? res.json() : null;
    }

    async function tryRefresh() {
      var rt = getRefresh();
      if (!rt) return false;
      try {
        var res = await fetch(baseUrl + "/auth/refresh", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: rt })
        });
        if (!res.ok) {
          setRefresh(null);
          accessToken = null;
          return false;
        }
        var pair = await res.json();
        accessToken = pair.access_token;
        setRefresh(pair.refresh_token);
        return true;
      } catch (e) {
        return false;
      }
    }

    async function loadAll() {
      var results = await Promise.all([
        jsonFetch("/auth/me"),
        jsonFetch("/shipments?page=1&page_size=500"),
        jsonFetch("/trucks"),
      ]);
      currentUser = results[0];
      cache.shipments = (results[1] && results[1].items) || [];
      cache.trucks = results[2] || [];
      cache.docs = {};
      ready = true; // the app opens now; documents fill in behind it
      loadDocsInBackground(cache.shipments, cache.docs);
    }

    // Documents are fetched per shipment. Doing that before opening the app made sign-in take
    // many seconds on the free host, so it runs afterwards with a small concurrency limit.
    function loadDocsInBackground(shipments, target) {
      var queue = shipments.slice();
      var workers = [];
      for (var w = 0; w < 4; w++) {
        workers.push((async function () {
          while (queue.length && cache.docs === target) {
            var s = queue.shift();
            try {
              target[s.ref] = await jsonFetch("/shipments/" + encodeURIComponent(s.ref) + "/documents");
            } catch (e) {
              target[s.ref] = [];
            }
          }
        })());
      }
      Promise.all(workers).then(function () {
        if (cache.docs === target) window.dispatchEvent(new Event("pl-docs-loaded"));
      });
    }

    function writeThrough(fn, rollback) {
      Promise.resolve()
        .then(fn)
        .catch(function (err) {
          if (rollback) rollback();
          showError((err && err.message) ? err.message : "Could not save changes to server.");
        });
    }

    return {
      isDemo: function () { return false; },
      token: function () { return accessToken; },
      apiBase: function () { return baseUrl; },
      needsAuth: function () { return !ready; },
      canWrite: function () { return currentUser && (currentUser.role === "admin" || currentUser.role === "ops"); },
      user: function () { return currentUser; },
      init: async function () {
        if (getRefresh() && (await tryRefresh())) {
          await loadAll();
          return { ok: true };
        }
        return { ok: false, needsLogin: true };
      },
      login: async function (email, password) {
        var res = await fetch(baseUrl + "/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: email, password: password })
        });
        if (!res.ok) {
          var msg = "Invalid email or password.";
          try {
            var d = await res.json();
            if (d && d.message) msg = d.message;
          } catch (e) {}
          var loginError = new Error(msg);
          loginError.retryAfter = parseInt(res.headers.get("Retry-After") || "0", 10) || 0;
          throw loginError;
        }
        var pair = await res.json();
        accessToken = pair.access_token;
        setRefresh(pair.refresh_token);
        await loadAll();
        return { ok: true, user: currentUser };
      },
      options: async function () {
        try {
          var r = await fetch(baseUrl + "/auth/options");
          if (r.ok) { var d = await r.json(); return { demo_login: !!(d && d.demo_login) }; }
        } catch (e) {}
        return { demo_login: null };
      },
      demoLogin: async function () {
        var res = await fetch(baseUrl + "/auth/demo-login", { method: "POST" });
        if (!res.ok) {
          var msg = "Demo sign-in is not available.";
          try { var d = await res.json(); if (d && d.message) msg = d.message; } catch (e) {}
          var err = new Error(msg);
          err.retryAfter = parseInt(res.headers.get("Retry-After") || "0", 10) || 0;
          throw err;
        }
        var pair = await res.json();
        accessToken = pair.access_token;
        setRefresh(pair.refresh_token);
        await loadAll();
        return { ok: true, user: currentUser };
      },
      logout: function () {
        accessToken = null;
        currentUser = null;
        ready = false;
        setRefresh(null);
        cache = { shipments: [], trucks: [], docs: {} };
      },
      getShipments: function () { return cache.shipments; },
      getTrucks: function () { return cache.trucks; },
      getDocsIndex: function () { return cache.docs; },

      syncStatus: function (ref, status, note, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/" + encodeURIComponent(ref) + "/status", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: status, note: note || "" })
          });
        }, rollback);
      },
      syncEdit: function (ref, patch, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/" + encodeURIComponent(ref), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(patch)
          });
        }, rollback);
      },
      syncNote: function (ref, txt, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/" + encodeURIComponent(ref) + "/notes", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ txt: txt })
          });
        }, rollback);
      },
      syncBulkImport: function (items, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/bulk", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ shipments: items })
          });
        }, rollback);
      },
      syncAssign: function (ref, truckId, force, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/" + encodeURIComponent(ref) + "/assign", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ truck_id: truckId, force: !!force })
          });
        }, rollback);
      },
      syncReleaseShipment: function (ref, rollback) {
        writeThrough(function () {
          return jsonFetch("/shipments/" + encodeURIComponent(ref) + "/release", {
            method: "POST"
          });
        }, rollback);
      },
      syncReleaseTruck: function (truckId, rollback) {
        writeThrough(function () {
          return jsonFetch("/trucks/" + encodeURIComponent(truckId) + "/release", {
            method: "POST"
          });
        }, rollback);
      },
      syncSaveDriver: function (truckId, driver, rollback) {
        writeThrough(function () {
          return jsonFetch("/trucks/" + encodeURIComponent(truckId) + "/driver", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(driver)
          });
        }, rollback);
      },
      syncAddMaint: function (truckId, maint, rollback, onDone) {
        writeThrough(async function () {
          var updated = await jsonFetch("/trucks/" + encodeURIComponent(truckId) + "/maintenance", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(maint)
          });
          if (onDone && updated) onDone(updated);
        }, rollback);
      },
      syncSetMaint: function (truckId, maintId, status, rollback) {
        writeThrough(function () {
          return jsonFetch("/trucks/" + encodeURIComponent(truckId) + "/maintenance/" + encodeURIComponent(maintId), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ status: status })
          });
        }, rollback);
      },
      syncUpdateTruck: function (truckId, patch, rollback) {
        writeThrough(function () {
          return jsonFetch("/trucks/" + encodeURIComponent(truckId), {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(patch)
          });
        }, rollback);
      },
      syncCreateTruck: async function (truck) {
        return jsonFetch("/trucks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(truck)
        });
      },
      syncDeleteTruck: function (truckId, rollback) {
        writeThrough(function () {
          return jsonFetch("/trucks/" + encodeURIComponent(truckId), { method: "DELETE" });
        }, rollback);
      },
      uploadDoc: async function (ref, kind, file) {
        var fd = new FormData();
        fd.append("kind", kind);
        fd.append("file", file);
        return jsonFetch("/shipments/" + encodeURIComponent(ref) + "/documents", {
          method: "POST",
          body: fd
        });
      },
      downloadDoc: async function (docId) {
        var res = await rawFetch("/documents/" + encodeURIComponent(docId) + "/download", {}, false);
        return res.blob();
      },
      deleteDoc: async function (docId) {
        return jsonFetch("/documents/" + encodeURIComponent(docId), { method: "DELETE" });
      },
      listJobs: async function () {
        return jsonFetch("/jobs");
      },
      getJob: async function (jobRef) {
        return jsonFetch("/jobs/" + encodeURIComponent(jobRef));
      },
      getJobEvents: async function (jobRef) {
        return jsonFetch("/jobs/" + encodeURIComponent(jobRef) + "/events");
      },
      recordJobEvent: async function (jobRef, eventBody) {
        return jsonFetch("/jobs/" + encodeURIComponent(jobRef) + "/events", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(eventBody)
        });
      },
      listAvailableTrucks: async function (region, truckClass) {
        var q = [];
        if (region) q.push("region=" + encodeURIComponent(region));
        if (truckClass) q.push("class=" + encodeURIComponent(truckClass));
        return jsonFetch("/trucks/available" + (q.length ? "?" + q.join("&") : ""));
      },
      assignTruckToJob: async function (jobRef, truckId, force) {
        return jsonFetch("/jobs/" + encodeURIComponent(jobRef) + "/assign-truck", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ truck_id: truckId, force: !!force })
        });
      },
      createPickupRequest: async function (reqBody) {
        return jsonFetch("/pickup-requests", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(reqBody)
        });
      }
    };
  }

  window.PLData = API_URL ? createApiAdapter(API_URL) : createLocalAdapter();
})();
