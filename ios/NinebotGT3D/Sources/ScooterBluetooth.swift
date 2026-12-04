import CoreBluetooth
import Combine
import Foundation

struct FoundScooter: Identifiable {
    let id: UUID
    let peripheral: CBPeripheral
    var name: String
    var rssi: Int
}

struct CharacteristicValue: Identifiable {
    var id: String { "\(serviceUUID)-\(uuid)" }
    let serviceUUID: String
    let uuid: String
    let properties: String
    var value: String
}

final class ScooterBluetooth: NSObject, ObservableObject {
    @Published private(set) var state = "Bluetooth is starting…"
    @Published private(set) var devices: [FoundScooter] = []
    @Published private(set) var characteristics: [CharacteristicValue] = []
    @Published private(set) var connectedName = ""
    @Published private(set) var isScanning = false

    private var central: CBCentralManager!
    private var selectedPeripheral: CBPeripheral?
    private var wantsConnection = false
    private var reconnectAttempt = 0
    private let reconnectDelays: [TimeInterval] = [2, 4, 8, 15, 30, 60]

    override init() {
        super.init()
        central = CBCentralManager(delegate: self, queue: .main)
    }

    func scan() {
        guard central.state == .poweredOn else {
            state = "Turn on Bluetooth to scan."
            return
        }
        devices.removeAll()
        isScanning = true
        state = "Scanning nearby Bluetooth devices…"
        central.scanForPeripherals(withServices: nil, options: [CBCentralManagerScanOptionAllowDuplicatesKey: true])
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { [weak self] in
            guard let self, self.isScanning else { return }
            self.central.stopScan()
            self.isScanning = false
            self.state = "Scan finished — select your scooter to connect."
        }
    }

    func connect(_ device: FoundScooter) {
        guard central.state == .poweredOn else {
            state = "Bluetooth is not available."
            return
        }
        central.stopScan()
        isScanning = false
        wantsConnection = true
        reconnectAttempt = 0
        selectedPeripheral = device.peripheral
        connectedName = device.name
        state = "Connecting to \(device.name)…"
        central.connect(device.peripheral, options: nil)
    }

    func disconnect() {
        wantsConnection = false
        reconnectAttempt = 0
        if let selectedPeripheral {
            central.cancelPeripheralConnection(selectedPeripheral)
        }
        state = "Disconnected by user."
    }

    private func scheduleReconnect() {
        guard wantsConnection, let peripheral = selectedPeripheral else { return }
        let delay = reconnectDelays[min(reconnectAttempt, reconnectDelays.count - 1)]
        reconnectAttempt += 1
        state = "Connection lost — retrying in \(Int(delay))s."
        DispatchQueue.main.asyncAfter(deadline: .now() + delay) { [weak self, weak peripheral] in
            guard let self, let peripheral, self.wantsConnection,
                  self.central.state == .poweredOn else { return }
            self.state = "Reconnecting to \(self.connectedName)…"
            self.central.connect(peripheral, options: nil)
        }
    }

    private func render(_ data: Data?, uuid: String) -> String {
        guard let data, !data.isEmpty else { return "(empty)" }
        let bytes = [UInt8](data)
        if uuid == CBUUID(string: "2A19").uuidString, let first = bytes.first {
            return "\(first) %"
        }
        if uuid == CBUUID(string: "2A25").uuidString {
            if let text = String(data: data, encoding: .utf8) {
                guard text.count > 4 else { return String(repeating: "*", count: text.count) }
                return String(repeating: "*", count: max(0, text.count - 4)) + String(text.suffix(4))
            }
            return "<\(bytes.count) bytes, masked>"
        }
        if let text = String(data: data, encoding: .utf8),
           text.unicodeScalars.allSatisfy({ !CharacterSet.controlCharacters.contains($0) }) {
            return text.trimmingCharacters(in: .controlCharacters)
        }
        return data.map { String(format: "%02X", $0) }.joined(separator: " ")
    }
}

extension ScooterBluetooth: CBCentralManagerDelegate {
    func centralManagerDidUpdateState(_ central: CBCentralManager) {
        switch central.state {
        case .poweredOn: state = "Bluetooth ready — scan for your scooter."
        case .poweredOff: state = "Bluetooth is off. Turn it on and scan again."
        case .unauthorized: state = "Bluetooth permission is denied. Enable it in Settings."
        case .unsupported: state = "This device does not support Bluetooth LE."
        case .resetting: state = "Bluetooth is resetting…"
        case .unknown: state = "Bluetooth state is unknown."
        @unknown default: state = "Bluetooth is unavailable."
        }
    }

    func centralManager(_ central: CBCentralManager, didDiscover peripheral: CBPeripheral,
                        advertisementData: [String: Any], rssi RSSI: NSNumber) {
        let name = (advertisementData[CBAdvertisementDataLocalNameKey] as? String)
            ?? peripheral.name ?? "Unnamed BLE device"
        if let index = devices.firstIndex(where: { $0.id == peripheral.identifier }) {
            devices[index] = FoundScooter(id: peripheral.identifier, peripheral: peripheral, name: name, rssi: RSSI.intValue)
        } else {
            devices.append(FoundScooter(id: peripheral.identifier, peripheral: peripheral, name: name, rssi: RSSI.intValue))
        }
        devices.sort { $0.rssi > $1.rssi }
    }

    func centralManager(_ central: CBCentralManager, didConnect peripheral: CBPeripheral) {
        selectedPeripheral = peripheral
        peripheral.delegate = self
        reconnectAttempt = 0
        characteristics.removeAll()
        state = "Connected to \(peripheral.name ?? connectedName). Reading GATT…"
        peripheral.discoverServices(nil)
    }

    func centralManager(_ central: CBCentralManager, didFailToConnect peripheral: CBPeripheral, error: Error?) {
        state = "Connection failed: \(error?.localizedDescription ?? "unknown Bluetooth error")"
        scheduleReconnect()
    }

    func centralManager(_ central: CBCentralManager, didDisconnectPeripheral peripheral: CBPeripheral, error: Error?) {
        guard wantsConnection else {
            state = "Disconnected."
            return
        }
        scheduleReconnect()
    }
}

extension ScooterBluetooth: CBPeripheralDelegate {
    func peripheral(_ peripheral: CBPeripheral, didDiscoverServices error: Error?) {
        if let error {
            state = "Service discovery failed: \(error.localizedDescription)"
            return
        }
        guard let services = peripheral.services, !services.isEmpty else {
            state = "Connected, but no GATT services were exposed."
            return
        }
        for service in services {
            peripheral.discoverCharacteristics(nil, for: service)
        }
    }

    func peripheral(_ peripheral: CBPeripheral, didDiscoverCharacteristicsFor service: CBService, error: Error?) {
        if let error {
            state = "Characteristic discovery failed: \(error.localizedDescription)"
            return
        }
        for characteristic in service.characteristics ?? [] {
            let properties = characteristic.properties
            let names = [
                (CBCharacteristicProperties.read, "read"),
                (.write, "write"), (.writeWithoutResponse, "write-no-response"),
                (.notify, "notify"), (.indicate, "indicate")
            ].compactMap { properties.contains($0.0) ? $0.1 : nil }.joined(separator: ", ")
            characteristics.append(CharacteristicValue(
                serviceUUID: service.uuid.uuidString,
                uuid: characteristic.uuid.uuidString,
                properties: names.isEmpty ? "—" : names,
                value: properties.contains(.read) ? "Reading…" : "Not readable"
            ))
            // Deliberately read-only: never write values or subscribe to notifications.
            if properties.contains(.read) {
                peripheral.readValue(for: characteristic)
            }
        }
        state = "Connected — discovered \(characteristics.count) characteristic(s)."
    }

    func peripheral(_ peripheral: CBPeripheral, didUpdateValueFor characteristic: CBCharacteristic, error: Error?) {
        let serviceUUID = characteristic.service?.uuid.uuidString ?? ""
        guard let index = characteristics.firstIndex(where: {
            $0.uuid == characteristic.uuid.uuidString && $0.serviceUUID == serviceUUID
        }) else { return }
        characteristics[index].value = error.map { "Read failed: \($0.localizedDescription)" }
            ?? render(characteristic.value, uuid: characteristic.uuid.uuidString)
    }
}
