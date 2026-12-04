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
    "device-name", "device-id", "permission-note", "results", "empty", "count", "extra-services",
    "name-filter", "value-format", "battery-poll", "auto-read", "show-unreadable", "mask-serial",
    "reset-settings", "session-log", "clear-log", "export-log"
  ].map(id => [id, document.getElementById(id)]));

  const SETTINGS_KEY = "ninebot-bluefy-settings-v1";
  const defaults = { nameFilter: "", valueFormat: "decoded", batteryPoll: "30", autoRead: true, showUnreadable: true, maskSerial: true, extraServices: "" };
  let settings = { ...defaults };
  try { settings = { ...defaults, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}") }; } catch { /* use defaults if storage is unavailable */ }
  let device = null;
  let server = null;
  let connected = false;
  let generation = 0;
  let batteryTimer = null;
  let batteryReadBusy = false;
  let logLines = [];
  const readings = new Map();

  elements["name-filter"].value = settings.nameFilter;
  elements["value-format"].value = settings.valueFormat;
  elements["battery-poll"].value = settings.batteryPoll;
  elements["auto-read"].checked = settings.autoRead;
  elements["show-unreadable"].checked = settings.showUnreadable;
  elements["mask-serial"].checked = settings.maskSerial;
  elements["extra-services"].value = settings.extraServices;

  function persistSettings() {
    settings = {
      nameFilter: elements["name-filter"].value.trim(),
      valueFormat: elements["value-format"].value,
      batteryPoll: elements["battery-poll"].value,
      autoRead: elements["auto-read"].checked,
      showUnreadable: elements["show-unreadable"].checked,
      maskSerial: elements["mask-serial"].checked,
      extraServices: elements["extra-services"].value
    };
    try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings)); } catch { /* session still works without storage */ }
    renderEntries();
    setBatteryPolling();
  }

  function logEvent(message) {
    const time = new Date().toLocaleTimeString();
    logLines.push(`[${time}] ${message}`);
    if (logLines.length > 200) logLines = logLines.slice(-200);
    elements["session-log"].textContent = logLines.join("\n") || "No device activity yet.";
    elements["session-log"].scrollTop = elements["session-log"].scrollHeight;
  }

  function setStatus(message, tone = "") {
    elements.status.textContent = message;
    elements.status.className = `status ${tone}`.trim();
    elements["connection-dot"].style.background = tone === "connected" ? "#65dfff" : tone === "error" ? "#ff718f" : "#68758e";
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
      if (settings.maskSerial) {
        if (text.length <= 4) return "*".repeat(text.length);
        return "*".repeat(text.length - 4) + text.slice(-4);
      }
      if (settings.valueFormat === "hex") return [...bytes].map(value => value.toString(16).padStart(2, "0")).join(" ").toUpperCase();
      return text || "(empty)";
    }
    if (settings.valueFormat === "hex") return [...bytes].map(value => value.toString(16).padStart(2, "0")).join(" ").toUpperCase();
    try {
      const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes).replace(/\0+$/g, "");
      if (text && !/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/.test(text)) return text;
    } catch { /* render binary values below as hex */ }
    return [...bytes].map(value => value.toString(16).padStart(2, "0")).join(" ").toUpperCase();
  }

  function renderEntries() {
    const entries = [...readings.values()].filter(item => settings.showUnreadable || item.readable);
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
      value.textContent = item.error || (item.rawData ? bytesToDisplay(item.rawData, item.uuid) : item.value || "Not readable");
      card.append(top, service, value);
      if (item.readable) {
        const readButton = document.createElement("button");
        readButton.className = "entry-read";
        readButton.type = "button";
        readButton.textContent = item.reading ? "Reading…" : "Read now";
        readButton.disabled = !connected || item.reading;
        readButton.addEventListener("click", () => readCharacteristic(item.key));
        card.append(readButton);
      }
      elements.results.append(card);
    }
  }

  async function readAll(myGeneration) {
    readings.clear();
    try {
      const services = await server.getPrimaryServices();
      logEvent(`Connected to ${device.name || "unnamed device"}; found ${services.length} authorized service(s).`);
      for (const service of services) {
        if (myGeneration !== generation || !connected) return;
        let characteristics;
        try {
          characteristics = await service.getCharacteristics();
        } catch (error) {
          readings.set(`${service.uuid}-unavailable`, {
            name: "Service access unavailable", uuid: "—", serviceUUID: service.uuid,
            properties: [], state: "blocked", readable: false, error: error.message || "Permission denied"
          });
          continue;
        }
        for (const characteristic of characteristics) {
          const props = characteristic.properties;
          const propertyNames = ["read", "write", "writeWithoutResponse", "notify", "indicate"]
            .filter(name => props[name]);
          const key = `${service.uuid}-${characteristic.uuid}`;
          const item = {
            key,
            characteristic,
            name: names.get(characteristic.uuid) || "Vendor-specific characteristic",
            uuid: characteristic.uuid,
            serviceUUID: service.uuid,
            properties: propertyNames,
            readable: props.read,
            state: props.read ? "readable" : "view only",
            value: props.read ? (settings.autoRead ? "Reading…" : "Tap Read now") : "Not readable",
            error: ""
          };
          readings.set(key, item);
          renderEntries();
          if (props.read && settings.autoRead) await readCharacteristic(key, false);
        }
      }
      if (myGeneration === generation && connected) {
        renderEntries();
        setStatus(`Connected. Discovered ${services.length} accessible service(s) and ${readings.size} characteristic(s).`, "connected");
        const note = "The browser exposes only the services authorized for this session. Add a known scooter service UUID in Settings and reconnect to request it.";
        elements["permission-note"].textContent = note;
        elements["permission-note"].hidden = false;
        logEvent(`Characteristic discovery complete: ${readings.size} item(s).`);
        setBatteryPolling();
      }
    } catch (error) {
      if (myGeneration === generation) setStatus(`Could not discover GATT services: ${error.message || error}`, "error");
    }
  }

  async function readCharacteristic(key, updateStatus = true) {
    const item = readings.get(key);
    if (!connected || !item || !item.readable || item.reading) return;
    item.reading = true;
    item.error = "";
    renderEntries();
    if (updateStatus) setStatus(`Reading ${item.name}…`, "connected");
    try {
      item.rawData = await item.characteristic.readValue();
      item.value = bytesToDisplay(item.rawData, item.uuid);
      logEvent(`Read ${item.name} (${item.uuid}) successfully.`);
    } catch (error) {
      item.error = `Read failed: ${error.message || "Bluetooth error"}`;
      logEvent(`Read ${item.name} failed: ${error.message || "Bluetooth error"}`);
    } finally {
      item.reading = false;
      renderEntries();
      if (updateStatus && connected) setStatus("Connected. Read request finished.", "connected");
    }
  }

  function setBatteryPolling() {
    if (batteryTimer) clearInterval(batteryTimer);
    batteryTimer = null;
    const seconds = Number(settings.batteryPoll);
    if (!connected || !seconds) return;
    batteryTimer = setInterval(async () => {
      if (batteryReadBusy || !connected) return;
      const battery = [...readings.entries()].find(([, item]) => item.uuid === UUID.battery && item.readable);
      if (!battery) return;
      batteryReadBusy = true;
      try { await readCharacteristic(battery[0], false); }
      finally { batteryReadBusy = false; }
    }, seconds * 1000);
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
      const namePrefix = elements["name-filter"].value.trim();
      const requestOptions = namePrefix
        ? { filters: [{ namePrefix }], optionalServices }
        : { acceptAllDevices: true, optionalServices };
      device = await navigator.bluetooth.requestDevice(requestOptions);
      if (!device.gatt) throw new Error("This device does not expose a GATT server.");
      device.addEventListener("gattserverdisconnected", onDisconnected);
      elements["device-name"].textContent = device.name || "Unnamed BLE device";
      elements["device-id"].textContent = device.id || "";
      elements["device-panel"].hidden = false;
      setStatus("Connecting to the selected device…");
      server = await device.gatt.connect();
      connected = true;
      logEvent(`GATT connection opened for ${device.name || "unnamed device"}.`);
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
        ? "No device was selected. Tap Scan real devices to try again."
        : (error.message || "Bluetooth connection failed.");
      setStatus(message, error.name === "NotFoundError" ? "" : "error");
    } finally {
      elements.connect.disabled = false;
    }
  }

  function onDisconnected() {
    connected = false;
    generation += 1;
    if (batteryTimer) clearInterval(batteryTimer);
    batteryTimer = null;
    elements.disconnect.disabled = true;
    elements.refresh.disabled = true;
    logEvent("Bluetooth link disconnected.");
    setStatus("Bluetooth disconnected. Tap Scan and connect to reconnect.");
  }

  async function disconnect() {
    generation += 1;
    connected = false;
    if (batteryTimer) clearInterval(batteryTimer);
    batteryTimer = null;
    if (device) device.removeEventListener("gattserverdisconnected", onDisconnected);
    if (device && device.gatt && device.gatt.connected) device.gatt.disconnect();
    elements.disconnect.disabled = true;
    elements.refresh.disabled = true;
    setStatus("Disconnected.");
    logEvent("Disconnected by user.");
  }

  elements.connect.addEventListener("click", connect);
  elements.disconnect.addEventListener("click", disconnect);
  elements.refresh.addEventListener("click", async () => {
    if (!connected || !server || !server.connected) return;
    setStatus("Reading accessible characteristics…", "connected");
    await readAll(generation);
  });

  ["name-filter", "value-format", "battery-poll", "auto-read", "show-unreadable", "mask-serial", "extra-services"]
    .forEach(id => elements[id].addEventListener(id === "name-filter" || id === "extra-services" ? "input" : "change", persistSettings));

  elements["auto-read"].addEventListener("change", async () => {
    if (!settings.autoRead || !connected) return;
    for (const [key, item] of readings) {
      if (item.readable && !item.rawData) await readCharacteristic(key, false);
    }
  });

  elements["reset-settings"].addEventListener("click", () => {
    elements["name-filter"].value = defaults.nameFilter;
    elements["value-format"].value = defaults.valueFormat;
    elements["battery-poll"].value = defaults.batteryPoll;
    elements["auto-read"].checked = defaults.autoRead;
    elements["show-unreadable"].checked = defaults.showUnreadable;
    elements["mask-serial"].checked = defaults.maskSerial;
    elements["extra-services"].value = defaults.extraServices;
    persistSettings();
  });

  elements["clear-log"].addEventListener("click", () => {
    logLines = [];
    elements["session-log"].textContent = "Log cleared.";
  });

  elements["export-log"].addEventListener("click", () => {
    const text = logLines.join("\n") || "No device activity recorded.";
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "ninebot-bluefy-session.txt";
    link.click();
    URL.revokeObjectURL(url);
  });

  if (!navigator.bluetooth || typeof navigator.bluetooth.requestDevice !== "function") {
    setStatus("Web Bluetooth is not available in this browser. Open this page in Bluefy on iPhone.", "error");
  } else {
    setStatus("Ready. Turn on the scooter, allow Bluetooth access, then scan.");
  }
})();
