(function () {
  "use strict";

  var form = document.getElementById("report-form");
  if (!form) return;

  var latInput = document.getElementById("lat");
  var lngInput = document.getElementById("lng");
  var statusEl = document.getElementById("status");
  var submitBtn = document.getElementById("submit-btn");
  var mapStatus = document.getElementById("map-status");
  var manual = document.getElementById("manual-coords");
  var fileInput = document.getElementById("video");
  var drop = document.getElementById("drop");
  var dropTitle = document.getElementById("drop-title");
  var dropSub = document.getElementById("drop-sub");
  var captureAck = document.getElementById("capture_ack");

  var state = { map: null, marker: null, lat: null, lng: null, busy: false };

  // ---- device id -------------------------------------------------------
  function uuid() {
    if (window.crypto && crypto.randomUUID) return "dev_" + crypto.randomUUID().replace(/-/g, "").slice(0, 16);
    return "dev_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
  }
  try {
    var deviceId = localStorage.getItem("rr_device_id");
    if (!deviceId) {
      deviceId = uuid();
      localStorage.setItem("rr_device_id", deviceId);
    }
    document.getElementById("device_id").value = deviceId;
  } catch (e) {
    document.getElementById("device_id").value = uuid();
  }
  document.getElementById("device").value = (navigator.userAgent || "").slice(0, 80);

  // ---- status ----------------------------------------------------------
  function setStatus(msg, cls) {
    statusEl.textContent = msg || "";
    statusEl.className = "status" + (cls ? " " + cls : "");
  }

  // ---- map -------------------------------------------------------------
  function setPin(lat, lng, opts) {
    opts = opts || {};
    state.lat = lat;
    state.lng = lng;
    latInput.value = lat.toFixed(6);
    lngInput.value = lng.toFixed(6);
    if (mapStatus) {
      mapStatus.textContent = "Pin set at " + lat.toFixed(5) + ", " + lng.toFixed(5) + ". Click again to move it.";
      mapStatus.className = "map-status ok";
    }
    if (state.map && window.L) {
      if (!state.marker) {
        state.marker = L.marker([lat, lng], { draggable: true }).addTo(state.map);
        state.marker.on("dragend", function () {
          var p = state.marker.getLatLng();
          setPin(p.lat, p.lng);
        });
      } else {
        state.marker.setLatLng([lat, lng]);
      }
      if (opts.pan) state.map.setView([lat, lng], Math.max(state.map.getZoom(), 16));
    }
  }

  function initMap() {
    if (!window.L) {
      if (mapStatus) {
        mapStatus.textContent = "Map could not load. Open “Enter coordinates manually” and type the pin.";
        mapStatus.className = "map-status bad";
      }
      if (manual) manual.open = true;
      return;
    }
    var start = [33.5983, 73.0521];
    state.map = L.map("map", { zoomControl: true }).setView(start, 13);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors"
    }).addTo(state.map);
    state.map.on("click", function (e) {
      setPin(e.latlng.lat, e.latlng.lng);
    });
  }
  initMap();

  // sync manual coordinate fields (change, not input, avoids loops)
  [latInput, lngInput].forEach(function (el) {
    el.addEventListener("change", function () {
      var lat = parseFloat(latInput.value);
      var lng = parseFloat(lngInput.value);
      if (isFinite(lat) && isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
        setPin(lat, lng, { pan: true });
      }
    });
  });

  var geoBtn = document.getElementById("geo-btn");
  if (geoBtn) {
    geoBtn.addEventListener("click", function () {
      if (!navigator.geolocation) {
        setStatus("This browser cannot read your location. Enter the pin manually.", "error");
        if (manual) manual.open = true;
        return;
      }
      geoBtn.disabled = true;
      geoBtn.textContent = "Locating…";
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          setPin(pos.coords.latitude, pos.coords.longitude, { pan: true });
          geoBtn.disabled = false;
          geoBtn.textContent = "Use my location";
        },
        function () {
          geoBtn.disabled = false;
          geoBtn.textContent = "Use my location";
          setStatus("Location permission was denied. Click the map or enter coordinates manually.", "error");
          if (manual) manual.open = true;
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 }
      );
    });
  }

  // ---- file picker -----------------------------------------------------
  function describeFile(file) {
    if (!file) return;
    var mb = file.size / (1024 * 1024);
    dropTitle.textContent = file.name;
    dropSub.textContent = mb.toFixed(1) + " MB · ready to upload";
  }

  if (fileInput) {
    fileInput.addEventListener("change", function () {
      describeFile(fileInput.files && fileInput.files[0]);
    });
  }

  if (drop) {
    ["dragenter", "dragover"].forEach(function (evt) {
      drop.addEventListener(evt, function (e) {
        e.preventDefault();
        drop.classList.add("dragover");
      });
    });
    ["dragleave", "drop"].forEach(function (evt) {
      drop.addEventListener(evt, function (e) {
        e.preventDefault();
        drop.classList.remove("dragover");
      });
    });
    drop.addEventListener("drop", function (e) {
      var files = e.dataTransfer && e.dataTransfer.files;
      if (!files || !files.length) return;
      try {
        var dt = new DataTransfer();
        dt.items.add(files[0]);
        fileInput.files = dt.files;
        describeFile(files[0]);
      } catch (err) {
        dropTitle.textContent = "Use the file picker for this browser";
      }
    });
  }

  // ---- submit ----------------------------------------------------------
  form.addEventListener("submit", function (e) {
    e.preventDefault();
    if (state.busy) return;

    var file = fileInput.files && fileInput.files[0];
    if (!file) {
      setStatus("Choose a video first.", "error");
      fileInput.focus();
      return;
    }

    var lat = parseFloat(latInput.value);
    var lng = parseFloat(lngInput.value);
    if (!isFinite(lat) || !isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      setStatus("Drop a pin on the map (or type coordinates) before building the annex.", "error");
      if (manual) manual.open = true;
      if (state.map) state.map.getContainer().scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    if (!captureAck.checked) {
      setStatus("Tick the capture confirmation before building the annex.", "error");
      captureAck.focus();
      return;
    }

    state.busy = true;
    submitBtn.disabled = true;
    submitBtn.textContent = "Building annex…";
    setStatus("Uploading and analysing. This usually takes 10–30 seconds…", "loading");

    var fd = new FormData(form);
    fd.set("lat", latInput.value);
    fd.set("lng", lngInput.value);

    fetch("/api/reports", { method: "POST", body: fd })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (!res.ok) throw new Error(data.detail || "The server could not build the annex.");
          return data;
        });
      })
      .then(function (data) {
        setStatus("Annex ready. Opening the report…", "loading");
        window.location.href = data.url;
      })
      .catch(function (err) {
        state.busy = false;
        submitBtn.disabled = false;
        submitBtn.textContent = "Build my annex";
        setStatus(err.message || "Something went wrong. Try again.", "error");
      });
  });
})();
