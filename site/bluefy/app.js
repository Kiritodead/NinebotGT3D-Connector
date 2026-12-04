(() => {
  const UUID = {
    batteryService: "0000180f-0000-1000-8000-00805f9b34fb",
    deviceInfoService: "0000180a-0000-1000-8000-00805f9b34fb",
    battery: "00002a19-0000-1000-8000-00805f9b34fb",
    manufacturer: "00002a29-0000-1000-8000-00805f9b34fb",
    model: "00002a24-0000-1000-8000-00805f9b34fb",
    serial: "00002a25-0000-1000-8000-00805f9b34fb",
    hardware: "00002a27-0000-1000-8000-00805f9b34fb",
    firmware: "00002a26-0000-1000-8000-00805f9b34fb",
    software: "00002a28-0000-1000-8000-00805f9b34fb"
  };
  const names = new Map([
    [UUID.battery, "Battery Level"], [UUID.manufacturer, "Manufacturer"],
    [UUID.model, "Model Number"], [UUID.serial, "Serial Number"],
    [UUID.hardware, "Hardware Revision"], [UUID.firmware, "Firmware Revision"],
    [UUID.software, "Software Revision"]
  ]);
  const elements = Object.fromEntries([
    "status", "connection-dot", "connect", "disconnect", "refresh", "device-panel",
    "device-name", "device-id", "permission-note", "results", "empty", "count", "extra-services"
  ].map(id => [id, document.getElementById(id)]));

  let device = null;
  let server = null;
  let connected = false;
  let generation = 0;
  const readings = new Map();

  function setStatus(message, tone = "") {
    elements.status.textContent = message;
    elements.status.className = `status ${tone}`.trim();
    elements["connection-dot"].style.background = tone === "connected" ? "#9bea70" : tone === "error" ? "#ff7969" : "#68776a";
  }

  function canonicalServiceUUID(value) {
    const trimmed = value.trim();
    if (!trimmed) return null;
    if (!window.BluetoothUUID || typeof BluetoothUUID.getService !== "function") {
      throw new Error("This Bluefy version does not expose BluetoothUUID support.");
    }
    return BluetoothUUID.getService(trimmed);
  }

  function getOptionalServices() {
    const services = new Set([UUID.deviceInfoService, UUID.batteryService]);
    const custom = elements["extra-services"].value.split(/[\s,;]+/).filter(Boolean);
    for (const item of custom) {
      try {
        services.add(canonicalServiceUUID(item));
      } catch {
        throw new Error(`Invalid service UUID: ${item}`);
      }
    }
    return [...services];
  }

  function bytesToDisplay(data, uuid) {
    const bytes = new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
    if (uuid === UUID.battery) return bytes.length ? `${bytes[0]} %` : "(empty)";
    if (!bytes.length) return "(empty)";
    if (uuid === UUID.serial) {
      let text;
      try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes).replace(/\0+$/g, ""); }
      catch { return `<${bytes.length} bytes, masked>`; }
      if (text.length <= 4) return "*".repeat(text.length);
      return "*".repeat(text.length - 4) + text.slice(-4);
    }
    try {
      const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes).replace(/\0+$/g, "");
      if (text && !/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/.test(text)) return text;
    } catch { /* render binary values below as hex */ }
    return [...bytes].map(value => value.toString(16).padStart(2, "0")).join(" ").toUpperCase();
  }

  function renderEntries() {
    const entries = [...readings.values()];
    elements.results.replaceChildren();
    elements.count.textContent = String(entries.length);
    elements.empty.hidden = entries.length > 0;
    for (const item of entries) {
      const card = document.createElement("article");
      card.className = "entry";
      const top = document.createElement("div");
      top.className = "entry-top";
      const details = document.createElement("div");
      const title = document.createElement("div");
      title.className = "entry-name";
      title.textContent = item.name;
      const uuid = document.createElement("div");
      uuid.className = "entry-uuid";
      uuid.textContent = item.uuid;
      details.append(title, uuid);
      const state = document.createElement("span");
      state.className = "count";
      state.textContent = item.state;
      top.append(details, state);
      const service = document.createElement("div");
      service.className = "entry-service";
      service.textContent = `Service ${item.serviceUUID} · ${item.properties.join(", ") || "no properties"}`;
      const value = document.createElement("div");
      value.className = `entry-value${item.error ? " error" : ""}`;
      value.textContent = item.error || item.value || "Not readable";
      card.append(top, service, value);
      elements.results.append(card);
    }
  }

  async function readAll(myGeneration) {
    readings.clear();
    try {
      const services = await server.getPrimaryServices();
      for (const service of services) {
        if (myGeneration !== generation || !connected) return;
        let characteristics;
        try {
          characteristics = await service.getCharacteristics();
        } catch (error) {
          readings.set(`${service.uuid}-unavailable`, {
            name: "Service access unavailable", uuid: "—", serviceUUID: service.uuid,
            properties: [], state: "blocked", error: error.message || "Permission denied"
          });
          continue;
        }
        for (const characteristic of characteristics) {
          const props = characteristic.properties;
          const propertyNames = ["read", "write", "writeWithoutResponse", "notify", "indicate"]
            .filter(name => props[name]);
          const key = `${service.uuid}-${characteristic.uuid}`;
          const item = {
            name: names.get(characteristic.uuid) || "Vendor-specific characteristic",
            uuid: characteristic.uuid,
            serviceUUID: service.uuid,
            properties: propertyNames,
            state: props.read ? "readable" : "view only",
            value: props.read ? "Reading…" : "Not readable",
            error: ""
          };
          readings.set(key, item);
          renderEntries();
          if (props.read) {
            try {
              const value = await characteristic.readValue();
              item.value = bytesToDisplay(value, characteristic.uuid);
            } catch (error) {
              item.error = `Read failed: ${error.message || "Bluetooth error"}`;
            }
          }
        }
      }
      if (myGeneration === generation && connected) {
        renderEntries();
        setStatus(`Connected. Discovered ${services.length} accessible service(s) and ${readings.size} characteristic(s).`, "connected");
        const note = services.length <= 2
          ? "Only the requested standard services are visible. For scooter-specific GATT data, enter the exact service UUID under Advanced and reconnect."
          : "Only services authorized in the browser's Bluetooth permission are listed.";
        elements["permission-note"].textContent = note;
        elements["permission-note"].hidden = false;
      }
    } catch (error) {
      if (myGeneration === generation) setStatus(`Could not discover GATT services: ${error.message || error}`, "error");
    }
  }

  async function connect() {
    if (!navigator.bluetooth || typeof navigator.bluetooth.requestDevice !== "function") {
      setStatus("Web Bluetooth is unavailable. Open this page in Bluefy on your iPhone, allow Bluetooth access, and try again.", "error");
      return;
    }
    let optionalServices;
    try { optionalServices = getOptionalServices(); }
    catch (error) { setStatus(error.message, "error"); return; }

    elements.connect.disabled = true;
    setStatus("Choose your scooter in the Bluetooth device picker…");
    try {
      // Must be invoked directly from the user's click; the browser owns the device picker.
      device = await navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices });
      if (!device.gatt) throw new Error("This device does not expose a GATT server.");
      device.addEventListener("gattserverdisconnected", onDisconnected);
      elements["device-name"].textContent = device.name || "Unnamed BLE device";
      elements["device-id"].textContent = device.id || "";
      elements["device-panel"].hidden = false;
      setStatus("Connecting to the selected device…");
      server = await device.gatt.connect();
      connected = true;
      elements.disconnect.disabled = false;
      elements.refresh.disabled = false;
      const current = ++generation;
      setStatus("Connected. Discovering authorized services…", "connected");
      await readAll(current);
    } catch (error) {
      connected = false;
      elements.disconnect.disabled = true;
      elements.refresh.disabled = true;
      const message = error.name === "NotFoundError"
        ? "No device was selected. Tap Scan and connect to try again."
        : (error.message || "Bluetooth connection failed.");
      setStatus(message, error.name === "NotFoundError" ? "" : "error");
    } finally {
      elements.connect.disabled = false;
    }
  }

  function onDisconnected() {
    connected = false;
    generation += 1;
    elements.disconnect.disabled = true;
    elements.refresh.disabled = true;
    setStatus("Bluetooth disconnected. Tap Scan and connect to reconnect.");
  }

  async function disconnect() {
    generation += 1;
    connected = false;
    if (device) device.removeEventListener("gattserverdisconnected", onDisconnected);
    if (device && device.gatt && device.gatt.connected) device.gatt.disconnect();
    elements.disconnect.disabled = true;
    elements.refresh.disabled = true;
    setStatus("Disconnected.");
  }

  elements.connect.addEventListener("click", connect);
  elements.disconnect.addEventListener("click", disconnect);
  elements.refresh.addEventListener("click", async () => {
    if (!connected || !server || !server.connected) return;
    setStatus("Reading accessible characteristics…", "connected");
    await readAll(generation);
  });

  if (!navigator.bluetooth || typeof navigator.bluetooth.requestDevice !== "function") {
    setStatus("Web Bluetooth is not available in this browser. Open this page in Bluefy on iPhone.", "error");
  } else {
    setStatus("Ready. Turn on the scooter, allow Bluetooth access, then scan.");
  }
})();
